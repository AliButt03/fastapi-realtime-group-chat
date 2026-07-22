from sqlalchemy.orm import Session

from ..models.summary_run import SummaryRun
from ..repositories.message_repository import MessageRepository
from ..repositories.summary_run_repository import SummaryRunRepository
from .summary_service import SummaryService, SummaryWindow


class SummaryRunNotFoundError(LookupError):
    pass


class InvalidSummaryRunStateError(RuntimeError):
    pass


class SummaryWorkflowService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.runs = SummaryRunRepository(session)
        self.messages = MessageRepository(session)

    def create_runs(self, group_ids: list[int], window: SummaryWindow) -> list[int]:
        run_ids: list[int] = []
        for group_id in group_ids:
            run = self.runs.get_by_group_window(
                group_id=group_id,
                window_start=window.start,
                window_end=window.end,
            )
            if run is None:
                run = self.runs.add(
                    group_id=group_id,
                    window_start=window.start,
                    window_end=window.end,
                    idempotency_key=SummaryService.idempotency_key(group_id, window),
                )
            elif run.status == "failed":
                # A corrected configuration may safely resume a failed window;
                # the final message's unique key still prevents duplication.
                run.status = "pending"
                run.error_message = None
            run_ids.append(run.id)
        self.session.commit()
        return run_ids

    def require_run(self, run_id: int, *, for_update: bool = False) -> SummaryRun:
        run = self.runs.get(run_id, for_update=for_update)
        if run is None:
            raise SummaryRunNotFoundError(f"Summary run {run_id} does not exist")
        return run

    def prepare_run(self, run_id: int) -> SummaryRun:
        run = self.require_run(run_id, for_update=True)
        if run.status in {"prepared", "generated", "saved", "notified"}:
            return run
        if run.status != "pending":
            raise InvalidSummaryRunStateError(
                f"Cannot prepare summary run from status {run.status}"
            )

        existing = self.messages.get_by_idempotency_key(run.idempotency_key)
        if existing is not None:
            run.message_id = existing.id
            run.status = "saved"
        else:
            window = SummaryWindow(start=run.window_start, end=run.window_end)
            rows, _ = self.messages.list_user_messages_for_window(
                group_id=run.group_id,
                window_start=window.start,
                window_end=window.end,
                limit=1,
            )
            if not rows:
                run.status = "failed"
                run.error_message = "No user messages remain in the summary window"
            else:
                run.status = "prepared"
        self.session.commit()
        self.session.refresh(run)
        return run

    def store_generated_summary(self, run_id: int, summary_text: str) -> SummaryRun:
        run = self.require_run(run_id, for_update=True)
        if run.status in {"generated", "saved", "notified"}:
            return run
        if run.status != "prepared":
            raise InvalidSummaryRunStateError(
                f"Cannot store AI output from status {run.status}"
            )
        normalized = summary_text.strip()
        if not normalized:
            raise InvalidSummaryRunStateError("Generated summary cannot be blank")
        run.generated_summary = normalized
        run.status = "generated"
        self.session.commit()
        self.session.refresh(run)
        return run

    def mark_failed(self, run_id: int, error: Exception) -> None:
        run = self.require_run(run_id, for_update=True)
        if run.status not in {"saved", "notified"}:
            run.status = "failed"
            run.error_message = str(error)[:1000]
            self.session.commit()

    def save_message(self, run_id: int) -> SummaryRun:
        run = self.require_run(run_id, for_update=True)
        if run.status in {"saved", "notified"}:
            return run
        if run.status != "generated" or run.generated_summary is None:
            raise InvalidSummaryRunStateError(
                f"Cannot save summary message from status {run.status}"
            )
        window = SummaryWindow(start=run.window_start, end=run.window_end)
        message = SummaryService(self.session).save_summary_text(
            group_id=run.group_id,
            window=window,
            idempotency_key=run.idempotency_key,
            summary_text=run.generated_summary,
        )
        run.message_id = message.id
        run.status = "saved"
        self.session.commit()
        self.session.refresh(run)
        return run

    def mark_notified(self, run_id: int) -> SummaryRun:
        run = self.require_run(run_id, for_update=True)
        if run.status == "notified":
            return run
        if run.status != "saved" or run.message_id is None:
            raise InvalidSummaryRunStateError(
                f"Cannot notify summary run from status {run.status}"
            )
        run.status = "notified"
        self.session.commit()
        self.session.refresh(run)
        return run
