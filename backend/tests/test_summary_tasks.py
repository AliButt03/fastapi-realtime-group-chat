from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.db.session import SessionFactory
from backend.app.models.group import Group
from backend.app.models.message import Message
from backend.app.models.user import User
from backend.app.services.summary_service import SummaryService
from backend.app.workers.tasks.scheduler_tasks import (
    enqueue_active_group_summaries,
    latest_summary_window,
)
from backend.app.workers.tasks.summary_tasks import execute_group_summary


class RecordingGeminiService:
    prompts: list[str] = []

    def __init__(self, settings: Settings) -> None:
        del settings

    def generate_summary(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "Generated task summary"

    def close(self) -> None:
        pass


def create_test_session_factory(db_session: Session) -> SessionFactory:
    def create_session() -> Session:
        return Session(
            bind=db_session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

    return create_session


def create_message_for_task(
    db_session: Session,
    created_at: datetime,
) -> tuple[Group, Message]:
    user = User(
        email="summary-task@example.com",
        full_name="Task User",
        password_hash="test-password-hash",
        provider="local",
        provider_sub=None,
    )
    db_session.add(user)
    db_session.flush()
    group = Group(name="Task Group", created_by_id=user.id)
    db_session.add(group)
    db_session.flush()
    message = Message(
        group_id=group.id,
        sender_id=user.id,
        content="Task transcript message",
        message_type="user",
        created_at=created_at,
    )
    db_session.add(message)
    db_session.flush()
    return group, message


def test_latest_summary_window_uses_fixed_utc_boundary() -> None:
    settings = Settings(_env_file=None)
    now = datetime(2026, 7, 21, 0, 4, tzinfo=UTC)

    window = latest_summary_window(now, settings)

    assert window.end == datetime(2026, 7, 20, 0, 5, tzinfo=UTC)
    assert window.start == datetime(2026, 7, 19, 0, 5, tzinfo=UTC)


def test_scheduler_enqueues_one_task_per_active_group(db_session: Session) -> None:
    window_end = datetime(2026, 7, 21, 0, 5, tzinfo=UTC)
    window = latest_summary_window(window_end, Settings(_env_file=None))
    existing_group_ids = set(
        SummaryService(db_session).list_active_group_ids(window)
    )
    group, _ = create_message_for_task(db_session, window_end - timedelta(hours=1))
    calls: list[tuple[int, str, str]] = []

    count = enqueue_active_group_summaries(
        window=window,
        session_factory=create_test_session_factory(db_session),
        enqueue=lambda group_id, start, end: calls.append((group_id, start, end)),
    )

    assert count == len(existing_group_ids) + 1
    assert {call[0] for call in calls} == existing_group_ids | {group.id}


def test_summary_task_calls_gemini_outside_session_and_is_idempotent(
    db_session: Session,
) -> None:
    RecordingGeminiService.prompts.clear()
    window_end = datetime(2026, 7, 21, 0, 5, tzinfo=UTC)
    window_start = window_end - timedelta(days=1)
    group, _ = create_message_for_task(db_session, window_start + timedelta(hours=1))
    session_factory = create_test_session_factory(db_session)
    gemini_factory = RecordingGeminiService

    first_id = execute_group_summary(
        group_id=group.id,
        window_start_iso=window_start.isoformat(),
        window_end_iso=window_end.isoformat(),
        settings=Settings(_env_file=None),
        session_factory=session_factory,
        gemini_factory=gemini_factory,
    )
    second_id = execute_group_summary(
        group_id=group.id,
        window_start_iso=window_start.isoformat(),
        window_end_iso=window_end.isoformat(),
        settings=Settings(_env_file=None),
        session_factory=session_factory,
        gemini_factory=gemini_factory,
    )

    assert first_id is not None
    assert second_id is None
    assert len(RecordingGeminiService.prompts) == 1
    stored = db_session.get(Message, first_id)
    assert stored is not None
    assert stored.sender_id is None
    assert stored.message_type == "system"
