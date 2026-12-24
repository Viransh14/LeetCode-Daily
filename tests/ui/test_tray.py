"""UI tests for AppSystemTray menu actions and tooltips."""

from __future__ import annotations

from leetcode_daily.core.models import ProviderStatus, ReminderMode
from leetcode_daily.ui.tray import AppSystemTray


def test_tray_menu_contains_required_actions_and_updates_tooltip(qtbot):
    tray = AppSystemTray()
    labels = [a.text() for a in tray._menu.actions() if not a.isSeparator()]
    for required in (
        "Open Dashboard",
        "Open LeetCode",
        "Check Submission Now",
        "Show Reminder",
        "Settings",
        "Startup Status",
        "Emergency Exit",
    ):
        assert required in labels

    tray.update_status(
        mode=ReminderMode.COMPLETED,
        provider_status=ProviderStatus.OK,
        reminder_time="22:00",
    )
    assert "Completed" in tray._tray.toolTip()

    tray.update_status(
        mode=ReminderMode.VERIFICATION_UNAVAILABLE,
        provider_status=ProviderStatus.OFFLINE,
        reminder_time="22:00",
    )
    assert "Offline" in tray._tray.toolTip()
