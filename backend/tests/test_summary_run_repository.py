from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.models.group import Group
from backend.app.models.message import Message
from backend.app.models.user import User
from backend.app.services.summary_service import SummaryWindow
from backend.app.services.summary_workflow_service import SummaryWorkflowService


def create_active_group(
    db_session: Session,
    window: SummaryWindow,
) -> Group:
    user = User(
        email="distributed-run@example.com",
        full_name="Distributed Run User",
        password_hash="test-password-hash",
        provider="local",
        provider_sub=None,
    )
    db_session.add(user)
    db_session.flush()
    group = Group(name="Distributed Run Group", created_by_id=user.id)
    db_session.add(group)
    db_session.flush()
    db_session.add(
        Message(
            group_id=group.id,
            sender_id=user.id,
            content="A message for the distributed summary",
            message_type="user",
            created_at=window.start + timedelta(hours=1),
        )
    )
    db_session.flush()
    return group


def test_summary_run_tracks_idempotent_workflow_state(db_session: Session) -> None:
    window = SummaryWindow(
        start=datetime(2026, 7, 21, 0, 5, tzinfo=UTC),
        end=datetime(2026, 7, 22, 0, 5, tzinfo=UTC),
    )
    group = create_active_group(db_session, window)
    service = SummaryWorkflowService(db_session)

    first_ids = service.create_runs([group.id], window)
    second_ids = service.create_runs([group.id], window)

    assert first_ids == second_ids
    run_id = first_ids[0]
    assert service.prepare_run(run_id).status == "prepared"
    assert service.store_generated_summary(run_id, "Generated result").status == (
        "generated"
    )
    saved = service.save_message(run_id)
    assert saved.status == "saved"
    assert saved.message_id is not None
    message = db_session.get(Message, saved.message_id)
    assert message is not None
    assert message.sender_id is None
    assert message.message_type == "system"
    assert service.mark_notified(run_id).status == "notified"


def test_failed_run_can_resume_without_duplicate_record(db_session: Session) -> None:
    window = SummaryWindow(
        start=datetime(2026, 7, 21, 0, 5, tzinfo=UTC),
        end=datetime(2026, 7, 22, 0, 5, tzinfo=UTC),
    )
    group = create_active_group(db_session, window)
    service = SummaryWorkflowService(db_session)
    run_id = service.create_runs([group.id], window)[0]
    service.mark_failed(run_id, RuntimeError("temporary configuration problem"))

    resumed_id = service.create_runs([group.id], window)[0]

    resumed = service.require_run(resumed_id)
    assert resumed_id == run_id
    assert resumed.status == "pending"
    assert resumed.error_message is None
