from datetime import UTC, datetime

from backend.app.core.config import Settings
from backend.app.workers.tasks.scheduler_tasks import latest_summary_window


def test_latest_summary_window_uses_fixed_utc_boundary() -> None:
    settings = Settings(_env_file=None)
    now = datetime(2026, 7, 21, 0, 4, tzinfo=UTC)

    window = latest_summary_window(now, settings)

    assert window.end == datetime(2026, 7, 20, 0, 5, tzinfo=UTC)
    assert window.start == datetime(2026, 7, 19, 0, 5, tzinfo=UTC)
