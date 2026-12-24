"""UI tests for DashboardWindow statistics and tables."""

from __future__ import annotations

from datetime import UTC, date, datetime

from leetcode_daily.core.models import (
    AcceptedSubmission,
    DailyRecord,
    DailyStatus,
    ProviderHealth,
    ProviderStatus,
)
from leetcode_daily.core.statistics import compute_statistics
from leetcode_daily.ui.dashboard_window import DashboardWindow


def test_dashboard_renders_honest_stats_and_submissions(qtbot):
    win = DashboardWindow()
    qtbot.addWidget(win)
    rec = DailyRecord(
        ist_date=date(2026, 12, 24),
        target_count=1,
        completed_count=1,
        status=DailyStatus.COMPLETED,
        provider_status=ProviderStatus.OK,
    )
    sub = AcceptedSubmission(
        provider="leetcode_graphql",
        submission_id="1",
        username="ViranshJ14",
        title="Add Two Numbers",
        title_slug="add-two-numbers",
        timestamp_utc=int(datetime(2026, 12, 24, 6, 15, 6, tzinfo=UTC).timestamp()),
    )
    stats = compute_statistics([rec], today=date(2026, 12, 24), total_verified_submissions=1)
    win.refresh(
        username="ViranshJ14",
        stats=stats,
        recent_submissions=[sub],
        daily_records=[rec],
        provider_health=ProviderHealth(provider="leetcode_graphql", status=ProviderStatus.OK),
        next_reminder_ist=datetime(2026, 12, 25, 22, 0, 0),
    )
    assert win._cur_streak.text() == "1"
    assert win._sub_table.rowCount() == 1
    assert win._hist_table.rowCount() == 1
    assert win._sub_table.item(0, 2).text() == "Add Two Numbers"


def test_dashboard_distinguishes_manual_import_from_verified(qtbot):
    win = DashboardWindow()
    qtbot.addWidget(win)
    manual_sub = AcceptedSubmission(
        provider="manual_import",
        submission_id="m-1",
        username="ViranshJ14",
        title="Imported Problem",
        title_slug="imported-problem",
        timestamp_utc=int(datetime(2026, 12, 24, 6, 15, 6, tzinfo=UTC).timestamp()),
        source="manual_import",
    )
    stats = compute_statistics(
        [],
        today=date(2026, 12, 24),
        total_verified_submissions=0,
        total_manual_submissions=1,
    )
    win.refresh(
        username="ViranshJ14",
        stats=stats,
        recent_submissions=[manual_sub],
        daily_records=[],
        provider_health=ProviderHealth(provider="leetcode_graphql", status=ProviderStatus.OK),
        next_reminder_ist=None,
    )
    assert win._total_subs.text() == "0"
    assert "manual" in win._sub_table.item(0, 3).text().lower()
    assert "unverified" in win._sub_table.item(0, 3).text().lower()
    assert "1 manually imported" in win._manual_note.text().lower()
