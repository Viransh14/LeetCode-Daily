"""UI tests for the persistent always-on-top reminder window."""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt

from leetcode_daily.core.models import ProviderStatus, ReminderMode
from leetcode_daily.ui.reminder_window import ReminderWindow


def test_reminder_window_flags_stay_on_top_and_do_not_steal_focus(qtbot):
    win = ReminderWindow(reduced_motion=True)
    qtbot.addWidget(win)
    flags = win.windowFlags()
    assert bool(flags & Qt.WindowType.WindowStaysOnTopHint)
    assert bool(flags & Qt.WindowType.WindowDoesNotAcceptFocus)
    assert win.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)


def test_ordinary_close_ignored_while_pending(qtbot):
    win = ReminderWindow(reduced_motion=True)
    qtbot.addWidget(win)
    win.update_state(
        username="ViranshJ14",
        ist_date=date(2026, 12, 24),
        mode=ReminderMode.PENDING,
        completed_count=0,
        target_count=1,
        current_streak=2,
        longest_streak=5,
        last_check_ist=None,
        provider_status=ProviderStatus.OK,
    )
    win.show()
    win.close()
    assert win.isVisible() is True

    win.allow_programmatic_close()
    win.close()
    assert win.isVisible() is False


def test_unavailable_state_displays_accurate_copy(qtbot):
    win = ReminderWindow(reduced_motion=True)
    qtbot.addWidget(win)
    win.update_state(
        username="ViranshJ14",
        ist_date=date(2026, 12, 24),
        mode=ReminderMode.VERIFICATION_UNAVAILABLE,
        completed_count=0,
        target_count=1,
        current_streak=0,
        longest_streak=0,
        last_check_ist=None,
        provider_status=ProviderStatus.OFFLINE,
        status_message="Verification is unavailable while offline.",
    )
    assert win.headline_text == "One problem. Every day."
    assert "unavailable" in win.subtitle_text.lower()


def test_manual_import_shown_as_imported_not_verified(qtbot):
    from datetime import UTC, datetime

    from leetcode_daily.core.models import AcceptedSubmission

    win = ReminderWindow(reduced_motion=True)
    qtbot.addWidget(win)
    sub = AcceptedSubmission(
        provider="manual_import",
        submission_id="m-42",
        username="ViranshJ14",
        title="Valid Sudoku",
        title_slug="valid-sudoku",
        timestamp_utc=int(datetime(2026, 12, 24, 16, 0, 0, tzinfo=UTC).timestamp()),
        source="manual_import",
    )
    win.update_state(
        username="ViranshJ14",
        ist_date=date(2026, 12, 24),
        mode=ReminderMode.COMPLETED,
        completed_count=1,
        target_count=1,
        current_streak=1,
        longest_streak=1,
        last_check_ist=None,
        provider_status=ProviderStatus.UNKNOWN,
        verified_submission=sub,
    )
    assert win._status_badge.text() == "IMPORTED"
    assert "verified" not in win._verified_lbl.text().lower()
    assert "not independently verified" in win.subtitle_text.lower()
