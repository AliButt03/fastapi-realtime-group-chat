from celery import Celery
from celery.schedules import crontab

from .config import get_settings


settings = get_settings()

celery_app = Celery(
    "chat_app",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=[
        "app.workers.tasks.scheduler_tasks",
        "app.workers.tasks.summary_tasks",
        "app.workers.tasks.ai_tasks",
        "app.workers.tasks.notification_tasks",
    ],
)
celery_app.conf.update(
    timezone="UTC",
    enable_utc=True,
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    result_expires=settings.celery_result_expires_seconds,
    task_routes={
        "chat-summary-scheduler": {"queue": "scheduler_queue"},
        "chat-summary-finalize": {"queue": "scheduler_queue"},
        "chat-summary-prepare": {"queue": "summary_queue"},
        "chat-summary-persist": {"queue": "summary_queue"},
        "chat-summary-ai": {"queue": "ai_queue"},
        "chat-summary-notify": {"queue": "notification_queue"},
    },
    beat_schedule={
        "chat-summary-scheduler": {
            "task": "chat-summary-scheduler",
            "schedule": crontab(
                hour=settings.summary_schedule_hour_utc,
                minute=settings.summary_schedule_minute_utc,
            ),
            "options": {"queue": "scheduler_queue"},
        }
    },
)
