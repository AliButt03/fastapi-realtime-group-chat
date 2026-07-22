from collections.abc import Callable

from sqlalchemy.exc import OperationalError

from ...core.celery_app import celery_app
from ...core.config import Settings, get_settings
from ...db.session import SessionFactory, SessionLocal
from ...services.gemini_service import (
    GeminiService,
    PermanentGeminiError,
    TemporaryGeminiError,
)
from ...services.summary_service import SummaryService, SummaryWindow
from ...services.summary_workflow_service import SummaryWorkflowService


GeminiServiceFactory = Callable[[Settings], GeminiService]


def execute_ai_summary(
    *,
    run_id: int,
    settings: Settings,
    session_factory: SessionFactory,
    gemini_factory: GeminiServiceFactory = GeminiService,
) -> int:
    with session_factory() as session:
        workflow = SummaryWorkflowService(session)
        run = workflow.require_run(run_id)
        if run.status in {"generated", "saved", "notified"}:
            return run_id
        window = SummaryWindow(start=run.window_start, end=run.window_end)
        prepared = SummaryService(session).prepare_summary(
            group_id=run.group_id,
            window=window,
            max_messages=settings.summary_max_messages,
            max_prompt_characters=settings.summary_max_prompt_characters,
        )
    if prepared is None:
        raise PermanentGeminiError("Summary input is no longer available")

    # AI latency is isolated in ai_queue and happens without an open database
    # session. The generated text is saved in PostgreSQL, not returned via Redis.
    gemini = gemini_factory(settings)
    try:
        generated = gemini.generate_summary(prepared.prompt)
    finally:
        gemini.close()

    with session_factory() as session:
        SummaryWorkflowService(session).store_generated_summary(run_id, generated)
    return run_id


@celery_app.task(
    name="chat-summary-ai",
    queue="ai_queue",
    ignore_result=False,
    autoretry_for=(TemporaryGeminiError, OperationalError),
    retry_backoff=True,
    retry_backoff_max=600,
    retry_jitter=True,
    max_retries=5,
)
def generate_summary_ai(run_id: int) -> int:
    try:
        return execute_ai_summary(
            run_id=run_id,
            settings=get_settings(),
            session_factory=SessionLocal,
        )
    except PermanentGeminiError as error:
        with SessionLocal() as session:
            SummaryWorkflowService(session).mark_failed(run_id, error)
        raise
