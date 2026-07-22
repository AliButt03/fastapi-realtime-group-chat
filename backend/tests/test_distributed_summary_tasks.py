from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.db.session import SessionFactory
from backend.app.models.group import Group
from backend.app.models.message import Message
from backend.app.models.summary_run import SummaryRun
from backend.app.models.user import User
from backend.app.services.summary_service import SummaryWindow
from backend.app.services.summary_workflow_service import SummaryWorkflowService
from backend.app.workers.tasks.ai_tasks import execute_ai_summary


class RecordingGeminiService:
    prompts: list[str] = []

    def __init__(self, settings: Settings) -> None:
        del settings

    def generate_summary(self, prompt: str) -> str:
        self.prompts.append(prompt)
        return "Distributed AI result"

    def close(self) -> None:
        pass


def create_session_factory(db_session: Session) -> SessionFactory:
    def factory() -> Session:
        return Session(
            bind=db_session.connection(),
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )

    return factory


def test_ai_step_persists_output_and_returns_only_run_id(
    db_session: Session,
) -> None:
    RecordingGeminiService.prompts.clear()
    window = SummaryWindow(
        start=datetime(2026, 7, 21, 0, 5, tzinfo=UTC),
        end=datetime(2026, 7, 22, 0, 5, tzinfo=UTC),
    )
    user = User(
        email="distributed-ai@example.com",
        full_name="Distributed AI User",
        password_hash="test-password-hash",
        provider="local",
        provider_sub=None,
    )
    db_session.add(user)
    db_session.flush()
    group = Group(name="Distributed AI Group", created_by_id=user.id)
    db_session.add(group)
    db_session.flush()
    db_session.add(
        Message(
            group_id=group.id,
            sender_id=user.id,
            content="Summarize this without sending it through Redis",
            message_type="user",
            created_at=window.start + timedelta(hours=1),
        )
    )
    db_session.flush()
    workflow = SummaryWorkflowService(db_session)
    run_id = workflow.create_runs([group.id], window)[0]
    workflow.prepare_run(run_id)

    returned = execute_ai_summary(
        run_id=run_id,
        settings=Settings(_env_file=None),
        session_factory=create_session_factory(db_session),
        gemini_factory=RecordingGeminiService,  # type: ignore[arg-type]
    )

    assert returned == run_id
    assert len(RecordingGeminiService.prompts) == 1
    stored = db_session.get(SummaryRun, run_id)
    db_session.refresh(stored)
    assert stored is not None
    assert stored.status == "generated"
    assert stored.generated_summary == "Distributed AI result"
