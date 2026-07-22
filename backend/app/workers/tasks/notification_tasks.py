from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError

from ...core.celery_app import celery_app
from ...core.config import get_settings
from ...db.session import SessionLocal
from ...services.notification_service import NotificationService
from ...services.summary_workflow_service import SummaryWorkflowService


@celery_app.task(
    name="chat-summary-notify",
    queue="notification_queue",
    ignore_result=False,
    autoretry_for=(RedisError, OperationalError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def publish_summary_notification(run_id: int) -> int:
    with SessionLocal() as session:
        workflow = SummaryWorkflowService(session)
        run = workflow.require_run(run_id)
        if run.status == "notified":
            return run_id
        if run.message_id is None:
            raise RuntimeError("A committed message is required before notification")
        group_id = run.group_id
        message_id = run.message_id

    service = NotificationService.from_settings(get_settings())
    try:
        service.publish_summary(group_id=group_id, message_id=message_id)
    finally:
        service.close()

    # Pub/Sub is at-least-once from this task's perspective: a retry may publish
    # twice if DB marking fails, so clients continue deduplicating by message ID.
    with SessionLocal() as session:
        SummaryWorkflowService(session).mark_notified(run_id)
    return run_id
