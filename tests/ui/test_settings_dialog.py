"""UI tests for SettingsDialog."""

from __future__ import annotations

from leetcode_daily.core.models import AppSettings
from leetcode_daily.ui.settings_dialog import SettingsDialog


def test_settings_dialog_round_trip(qtbot):
    initial = AppSettings(username="ViranshJ14", reminder_time="22:00", daily_target=1)
    dlg = SettingsDialog(initial)
    qtbot.addWidget(dlg)
    assert dlg.build_settings().username == "ViranshJ14"
    dlg._daily_target.setValue(2)
    dlg._interval.setValue(90)
    updated = dlg.build_settings()
    assert updated.daily_target == 2
    assert updated.verification_interval_seconds == 90
