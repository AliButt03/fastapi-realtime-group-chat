import logging
import random
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from celery import Task, chain, chord
from celery.canvas import Signature
from kombu.exceptions import OperationalError as BrokerOperationalError
from sqlalchemy.exc import OperationalError as DatabaseOperationalError

from ...core.celery_app import celery_app
from ...core.config import Settings, get_settings
from ...db.session import SessionFactory, SessionLocal
from ...services.summary_service import SummaryService, SummaryWindow
from ...services.summary_workflow_service import SummaryWorkflowService
from .ai_tasks import generate_summary_ai
from .notification_tasks import publish_summary_notification
from .summary_tasks import persist_summary_message, prepare_summary_run


logger = logging.getLogger(__name__)
WorkflowDispatcher = Callable[[list[int]], None]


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


def create_summary_runs(
    *,
    window: SummaryWindow,
    session_factory: SessionFactory,
) -> list[int]:
    with session_factory() as session:
        group_ids = SummaryService(session).list_active_group_ids(window)
        return SummaryWorkflowService(session).create_runs(group_ids, window)


def group_summary_chain(run_id: int) -> Signature:
    # This chain is the Celery equivalent of one BullMQ child flow. Every step
    # is routed to an isolated worker pool and passes only the PostgreSQL run ID.
    return chain(
        prepare_summary_run.s(run_id),
        generate_summary_ai.s(),
        persist_summary_message.s(),
        publish_summary_notification.s(),
    )


def dispatch_summary_chord(run_ids: list[int]) -> None:
    if not run_ids:
        return
    header = [group_summary_chain(run_id) for run_id in run_ids]
    # The chord is the parent flow. Redis DB 1 tracks child completion only;
    # PostgreSQL holds all durable workflow and business state.
    chord(header)(finalize_daily_workflow.s())


@celery_app.task(
    name="chat-summary-finalize",
    queue="scheduler_queue",
    ignore_result=True,
)
def finalize_daily_workflow(run_ids: list[int]) -> int:
    with SessionLocal() as session:
        runs = SummaryWorkflowService(session).runs.list_by_ids(run_ids)
        completed = sum(run.status == "notified" for run in runs)
    logger.info(
        "Distributed summary workflow completed: %s/%s notifications published",
        completed,
        len(run_ids),
    )
    return completed


@celery_app.task(
    bind=True,
    base=Task,
    name="chat-summary-scheduler",
    queue="scheduler_queue",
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
        window = SummaryWindow(start=window_end - timedelta(days=1), end=window_end)

    try:
        run_ids = create_summary_runs(window=window, session_factory=SessionLocal)
        dispatch_summary_chord(run_ids)
        return len(run_ids)
    except (DatabaseOperationalError, BrokerOperationalError) as error:
        countdown = min(2 ** self.request.retries, 300) + random.uniform(0, 1)
        raise self.retry(
            exc=error,
            countdown=countdown,
            kwargs={"window_end_iso": window.end.isoformat()},
        ) from error
