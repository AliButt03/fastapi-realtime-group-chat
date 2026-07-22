from backend.app.core.celery_app import celery_app
from backend.app.workers.tasks.scheduler_tasks import group_summary_chain


def test_group_chain_has_expected_order_and_small_identifier_payload() -> None:
    workflow = group_summary_chain(42)

    assert [signature.task for signature in workflow.tasks] == [
        "chat-summary-prepare",
        "chat-summary-ai",
        "chat-summary-persist",
        "chat-summary-notify",
    ]
    assert workflow.tasks[0].args == (42,)
    assert all(not signature.kwargs for signature in workflow.tasks)


def test_celery_routes_tasks_to_isolated_queues_and_keeps_chord_results() -> None:
    expected_routes = {
        "chat-summary-scheduler": "scheduler_queue",
        "chat-summary-finalize": "scheduler_queue",
        "chat-summary-prepare": "summary_queue",
        "chat-summary-persist": "summary_queue",
        "chat-summary-ai": "ai_queue",
        "chat-summary-notify": "notification_queue",
    }

    for task_name, queue in expected_routes.items():
        route = celery_app.conf.task_routes[task_name]
        assert route["queue"] == queue

    for task_name in (
        "chat-summary-prepare",
        "chat-summary-ai",
        "chat-summary-persist",
        "chat-summary-notify",
    ):
        assert celery_app.tasks[task_name].ignore_result is False
