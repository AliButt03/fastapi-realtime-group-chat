from collections.abc import Callable

from celery import Task
from sqlalchemy.exc import OperationalError

from ...core.celery_app import celery_app
from ...core.config import Settings, get_settings
from ...db.session import SessionFactory, SessionLocal
from ...services.gemini_service import GeminiService, TemporaryGeminiError
from ...services.summary_service import SummaryService, SummaryWindow


GeminiServiceFactory = Callable[[Settings], GeminiService]


def execute_group_summary(
    *,
    group_id: int,
    window_start_iso: str,
    window_end_iso: str,
    settings: Settings,
    session_factory: SessionFactory,
    gemini_factory: GeminiServiceFactory = GeminiService,
) -> int | None:
    window = SummaryWindow.from_iso(window_start_iso, window_end_iso)

    # Fetch and serialize the transcript in a short database session, then
    # release that connection before the slower external Gemini request.
    with session_factory() as session:
        prepared = SummaryService(session).prepare_summary(
            group_id=group_id,
            window=window,
            max_messages=settings.summary_max_messages,
            max_prompt_characters=settings.summary_max_prompt_characters,
        )
    if prepared is None:
        return None

    gemini = gemini_factory(settings)
    try:
        summary_text = gemini.generate_summary(prepared.prompt)
    finally:
        gemini.close()

    # PostgreSQL is the permanent source of truth. A new session rechecks the
    # idempotency key and atomically commits the null-sender system message.
    with session_factory() as session:
        message = SummaryService(session).save_summary(
            prepared=prepared,
            summary_text=summary_text,
        )
        return message.id


@celery_app.task(
    bind=True,
    base=Task,
    name="chat-summary-generate",
    ignore_result=True,
    autoretry_for=(TemporaryGeminiError, OperationalError),
    max_retries=5,
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
)
def generate_group_summary(
    self: Task,
    *,
    group_id: int,
    window_start_iso: str,
    window_end_iso: str,
) -> int | None:
    del self
    return execute_group_summary(
        group_id=group_id,
        window_start_iso=window_start_iso,
        window_end_iso=window_end_iso,
        settings=get_settings(),
        session_factory=SessionLocal,
    )
