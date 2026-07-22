from sqlalchemy.exc import OperationalError

from ...core.celery_app import celery_app
from ...db.session import SessionLocal
from ...services.summary_workflow_service import (
    InvalidSummaryRunStateError,
    SummaryWorkflowService,
)
from ...services.summary_service import InvalidSummaryOutputError


@celery_app.task(
    name="chat-summary-prepare",
    queue="summary_queue",
    ignore_result=False,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def prepare_summary_run(run_id: int) -> int:
    # This first child task validates permanent workflow state. Returning only
    # the run ID lets the next chain step work without a transcript in Redis.
    with SessionLocal() as session:
        run = SummaryWorkflowService(session).prepare_run(run_id)
        if run.status == "failed":
            raise InvalidSummaryRunStateError(
                run.error_message or "Summary preparation failed"
            )
    return run_id


@celery_app.task(
    name="chat-summary-persist",
    queue="summary_queue",
    ignore_result=False,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def persist_summary_message(run_id: int) -> int:
    # Gemini output was committed to summary_runs by the AI worker. This DB
    # worker converts it into the idempotent permanent system message.
    try:
        with SessionLocal() as session:
            SummaryWorkflowService(session).save_message(run_id)
    except (InvalidSummaryOutputError, InvalidSummaryRunStateError) as error:
        with SessionLocal() as session:
            SummaryWorkflowService(session).mark_failed(run_id, error)
        raise
    return run_id
