import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from celery import Task
from kombu.exceptions import OperationalError as BrokerOperationalError
from sqlalchemy.exc import OperationalError as DatabaseOperationalError

from ...core.celery_app import celery_app
from ...core.config import Settings, get_settings
from ...db.session import SessionFactory, SessionLocal
from ...services.summary_service import SummaryService, SummaryWindow
from .summary_tasks import generate_group_summary


SummaryEnqueuer = Callable[[int, str, str], None]


def latest_summary_window(now: datetime, settings: Settings) -> SummaryWindow:
    if now.tzinfo is None:
        raise ValueError("Scheduler time must be timezone-aware")
    utc_now = now.astimezone(UTC)
    window_end = utc_now.replace(
        hour=settings.summary_schedule_hour_utc,
        minute=settings.summary_schedule_minute_utc,
        second=0,
        microsecond=0,
    )
    if utc_now < window_end:
        window_end -= timedelta(days=1)
    return SummaryWindow(start=window_end - timedelta(days=1), end=window_end)


def enqueue_active_group_summaries(
    *,
    window: SummaryWindow,
    session_factory: SessionFactory,
    enqueue: SummaryEnqueuer,
) -> int:
    # The scheduler only discovers work. It passes small identifiers and fixed
    # timestamps to Celery rather than placing chat transcripts in Redis.
    with session_factory() as session:
        group_ids = SummaryService(session).list_active_group_ids(window)

    start_iso = window.start.isoformat()
    end_iso = window.end.isoformat()
    for group_id in group_ids:
        enqueue(group_id, start_iso, end_iso)
    return len(group_ids)


@celery_app.task(
    bind=True,
    base=Task,
    name="chat-summary-scheduler",
    ignore_result=True,
    max_retries=5,
)
def schedule_daily_summaries(
    self: Task,
    window_end_iso: str | None = None,
) -> int:
    settings = get_settings()
    if window_end_iso is None:
        window = latest_summary_window(datetime.now(UTC), settings)
    else:
        parsed_end = datetime.fromisoformat(window_end_iso)
        if parsed_end.tzinfo is None:
            raise ValueError("Scheduler window end must be timezone-aware")
        window_end = parsed_end.astimezone(UTC)
        window = SummaryWindow(
            start=window_end - timedelta(days=1),
            end=window_end,
        )

    def enqueue(group_id: int, start: str, end: str) -> None:
        generate_group_summary.apply_async(
            kwargs={
                "group_id": group_id,
                "window_start_iso": start,
                "window_end_iso": end,
            }
        )

    try:
        return enqueue_active_group_summaries(
            window=window,
            session_factory=SessionLocal,
            enqueue=enqueue,
        )
    except (DatabaseOperationalError, BrokerOperationalError) as error:
        # Retrying keeps the original window boundary. If some groups were
        # already enqueued, the database idempotency key absorbs duplicates.
        countdown = min(2 ** self.request.retries, 300) + random.uniform(0, 1)
        raise self.retry(
            exc=error,
            countdown=countdown,
            kwargs={"window_end_iso": window.end.isoformat()},
        ) from error
