from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models.summary_run import SummaryRun


class SummaryRunRepository:
    def __init__(self, session: Session) -> None:
        self.session = session

    def get(self, run_id: int, *, for_update: bool = False) -> SummaryRun | None:
        statement = select(SummaryRun).where(SummaryRun.id == run_id)
        if for_update:
            statement = statement.with_for_update()
        return self.session.scalar(statement)

    def get_by_group_window(
        self,
        *,
        group_id: int,
        window_start: datetime,
        window_end: datetime,
    ) -> SummaryRun | None:
        statement = select(SummaryRun).where(
            SummaryRun.group_id == group_id,
            SummaryRun.window_start == window_start,
            SummaryRun.window_end == window_end,
        )
        return self.session.scalar(statement)

    def add(
        self,
        *,
        group_id: int,
        window_start: datetime,
        window_end: datetime,
        idempotency_key: str,
    ) -> SummaryRun:
        run = SummaryRun(
            group_id=group_id,
            window_start=window_start,
            window_end=window_end,
            idempotency_key=idempotency_key,
            status="pending",
        )
        self.session.add(run)
        self.session.flush()
        return run

    def list_by_ids(self, run_ids: list[int]) -> list[SummaryRun]:
        if not run_ids:
            return []
        statement = select(SummaryRun).where(SummaryRun.id.in_(run_ids))
        return list(self.session.scalars(statement).all())
