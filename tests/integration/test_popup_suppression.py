"""Regression tests preventing repeated/unsolicited completion popups.

Tracks actual Qt QEvent.Show counts and widget visibility, not only internal flags.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path

from PySide6.QtCore import QEvent, QObject

from leetcode_daily.config import get_app_paths
from leetcode_daily.core.clock import IST, FixedClock
from leetcode_daily.core.models import (
    AcceptedSubmission,
    AppSettings,
    DailyStatus,
    ProviderStatus,
    ReminderMode,
    VerificationResult,
)
from leetcode_daily.services.controller import AppController
from leetcode_daily.storage.database import LocalDatabase


class _ShowCounter(QObject):
    """Records every real Qt Show event delivered to a widget."""

    def __init__(self, target: QObject) -> None:
        super().__init__(target)
        self.count = 0
        target.installEventFilter(self)

    def eventFilter(self, obj, event):  # type: ignore[override]
        if event.type() == QEvent.Type.Show:
            self.count += 1
        return False


class _StubProvider:
    name = "leetcode_graphql"

    def fetch_recent_accepted(self, username: str, limit: int = 20) -> VerificationResult:
        raise RuntimeError("Should not be called in synchronous test")


def _sub(sub_id: str, title: str, slug: str, dt_ist: datetime, user: str = "ViranshJ14"):
    return AcceptedSubmission(
        provider="leetcode_graphql",
        submission_id=sub_id,
        username=user,
        title=title,
        title_slug=slug,
        timestamp_utc=int(dt_ist.timestamp()),
    )


def _ok_res(clock: FixedClock, subs: list[AcceptedSubmission], user: str = "ViranshJ14"):
    return VerificationResult(
        provider="leetcode_graphql",
        status=ProviderStatus.OK,
        checked_at_utc=clock.now_utc(),
        username=user,
        submissions=subs,
    )


def _make_app(tmp_path: Path, now_ist: datetime, *, target: int = 1):
    paths = get_app_paths(override_dir=tmp_path)
    paths.ensure_dirs()
    db = LocalDatabase(paths.db_path)
    if target != 1:
        db.save_settings(AppSettings(daily_target=target))
    clock = FixedClock(now_ist)
    ctrl = AppController(
        db=db,
        paths=paths,
        clock=clock,
        provider=_StubProvider(),
        dismiss_delay_ms=60,
    )
    counter = _ShowCounter(ctrl.reminder_window)
    notifies: list[tuple[str, str]] = []
    ctrl.tray.notify = lambda title, msg, duration_ms=4000: notifies.append((title, msg))
    return ctrl, db, clock, counter, notifies


def test_completed_goal_at_startup_before_2200_zero_popups(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 12, 37, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)
    subs = [
        _sub("1", "Two Sum", "two-sum", datetime(2026, 12, 24, 11, 38, 0, tzinfo=IST)),
        _sub(
            "2",
            "Add Two Numbers",
            "add-two-numbers",
            datetime(2026, 12, 24, 11, 45, 0, tzinfo=IST),
        ),
    ]
    for s in subs:
        db.record_verified_submission(s, target_count=1)
    # Reload controller fresh simulating startup discovery of already-completed day
    ctrl.shutdown()
    db.close()

    ctrl2, db2, clock2, counter2, notifies2 = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl2.reminder_window)
    ctrl2.evaluate_now()
    ctrl2.on_verification_result(_ok_res(clock2, subs))
    assert ctrl2.reminder_window.isVisible() is False
    assert counter2.count == 0
    assert notifies2 == []
    ctrl2.shutdown()
    db2.close()


def test_completed_goal_at_startup_after_2200_zero_popups(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 22, 30, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)
    s = _sub("10", "Two Sum", "two-sum", datetime(2026, 12, 24, 11, 38, 0, tzinfo=IST))
    db.record_verified_submission(s, target_count=1)
    ctrl.shutdown()
    db.close()

    ctrl2, db2, clock2, counter2, notifies2 = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl2.reminder_window)
    ctrl2.evaluate_now()
    ctrl2.on_verification_result(_ok_res(clock2, [s]))
    assert ctrl2.reminder_window.isVisible() is False
    assert counter2.count == 0
    assert notifies2 == []
    ctrl2.shutdown()
    db2.close()


def test_repeated_ticks_and_identical_responses_when_completed_zero_popups(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 12, 37, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)
    subs = [
        _sub("1", "Two Sum", "two-sum", datetime(2026, 12, 24, 11, 38, 0, tzinfo=IST)),
        _sub(
            "2",
            "Add Two Numbers",
            "add-two-numbers",
            datetime(2026, 12, 24, 11, 45, 0, tzinfo=IST),
        ),
    ]
    for _ in range(5):
        ctrl.on_verification_result(_ok_res(clock, subs))
        clock.advance(seconds=60)
    for _ in range(10):
        ctrl._on_heartbeat()
        clock.advance(seconds=30)

    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 0
    assert notifies == []
    shown_events = [e for e in db.list_reminder_events() if e.event_type == "reminder_shown"]
    assert shown_events == []
    ctrl.shutdown()
    db.close()


def test_manual_preview_when_completed_closes_permanently_and_never_reopens(qtbot, tmp_path: Path):
    """Exact reproducer of the reported bug: 2/1 completed at 12:37 PM IST."""
    dt = datetime(2026, 12, 24, 12, 37, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)
    subs = [
        _sub("1", "Two Sum", "two-sum", datetime(2026, 12, 24, 11, 38, 0, tzinfo=IST)),
        _sub(
            "2",
            "Add Two Numbers",
            "add-two-numbers",
            datetime(2026, 12, 24, 11, 45, 0, tzinfo=IST),
        ),
    ]
    ctrl.on_verification_result(_ok_res(clock, subs))
    assert counter.count == 0

    # User explicitly previews Show Reminder once
    ctrl.force_show_reminder()
    assert ctrl.reminder_window.isVisible() is True
    assert counter.count == 1

    # User closes the popup with X
    ctrl.reminder_window.close()
    assert ctrl.reminder_window.isVisible() is False

    # Even if many heartbeat ticks and identical API responses arrive, popup MUST stay closed
    for _ in range(10):
        clock.advance(seconds=30)
        ctrl._on_heartbeat()
    for _ in range(3):
        clock.advance(seconds=60)
        ctrl.on_verification_result(_ok_res(clock, subs))

    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 1
    assert notifies == []
    bad_events = [
        e
        for e in db.list_reminder_events()
        if e.event_type == "reminder_shown" and e.detail == "completed"
    ]
    assert bad_events == []
    ctrl.shutdown()
    db.close()


def test_manual_preview_kept_open_does_not_spam_events_or_reopen_after_close(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 12, 37, 0, tzinfo=IST)
    ctrl, db, clock, counter, _ = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)
    subs = [_sub("1", "Two Sum", "two-sum", datetime(2026, 12, 24, 11, 38, 0, tzinfo=IST))]
    ctrl.on_verification_result(_ok_res(clock, subs))

    ctrl.force_show_reminder()
    assert counter.count == 1
    for _ in range(5):
        clock.advance(seconds=30)
        ctrl._on_heartbeat()
    # Still only 1 Show event, zero automatic reminder_shown events
    assert counter.count == 1
    assert [e for e in db.list_reminder_events() if e.event_type == "reminder_shown"] == []
    # User closes it; next ticks keep it closed
    ctrl.reminder_window.close()
    clock.advance(seconds=30)
    ctrl._on_heartbeat()
    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 1
    ctrl.shutdown()
    db.close()


def test_pending_to_completed_notifies_once_and_closing_prevents_reopen(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)

    # Incomplete at 22:00 -> popup appears once
    ctrl.on_verification_result(_ok_res(clock, []))
    assert ctrl.reminder_window.isVisible() is True
    assert counter.count == 1

    # Verified AC arrives -> exactly one success notification, then auto-hides
    clock.advance(seconds=60)
    sub = _sub("42", "Valid Parentheses", "valid-parentheses", clock.now_ist())
    ctrl.on_verification_result(_ok_res(clock, [sub]))
    assert len(notifies) == 1
    assert "Valid Parentheses" in notifies[0][1]
    qtbot.waitUntil(lambda: not ctrl.reminder_window.isVisible(), timeout=1500)

    # Subsequent ticks & identical API responses do NOT reopen or re-notify
    for _ in range(5):
        clock.advance(seconds=30)
        ctrl._on_heartbeat()
        ctrl.on_verification_result(_ok_res(clock, [sub]))
    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 1
    assert len(notifies) == 1
    ctrl.shutdown()
    db.close()


def test_closing_completed_popup_during_dismiss_delay_stays_closed(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt)
    ctrl._dismiss_delay_ms = 500
    qtbot.addWidget(ctrl.reminder_window)

    ctrl.on_verification_result(_ok_res(clock, []))
    assert counter.count == 1
    sub = _sub("43", "Binary Search", "binary-search", clock.now_ist())
    ctrl.on_verification_result(_ok_res(clock, [sub]))
    assert len(notifies) == 1

    # User immediately clicks X during the 500ms display period
    ctrl.reminder_window.close()
    assert ctrl.reminder_window.isVisible() is False
    for _ in range(5):
        clock.advance(seconds=30)
        ctrl._on_heartbeat()
    ctrl.on_verification_result(_ok_res(clock, [sub]))
    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 1
    ctrl.shutdown()
    db.close()


def test_restart_after_completion_does_not_replay_notification(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    ctrl1, db1, clock1, counter1, notifies1 = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl1.reminder_window)

    ctrl1.on_verification_result(_ok_res(clock1, []))
    sub = _sub("50", "Merge Two Sorted Lists", "merge-two-sorted-lists", clock1.now_ist())
    ctrl1.on_verification_result(_ok_res(clock1, [sub]))
    assert len(notifies1) == 1
    # Ack persisted in SQLite
    ack_key = "completion_ack:viranshj14:2026-12-24:1"
    assert db1.get_state(ack_key) is not None
    ctrl1.shutdown()
    db1.close()

    # Restart app on same date with same completion
    ctrl2, db2, clock2, counter2, notifies2 = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl2.reminder_window)
    ctrl2.evaluate_now()
    ctrl2.on_verification_result(_ok_res(clock2, [sub]))
    assert ctrl2.reminder_window.isVisible() is False
    assert counter2.count == 0
    assert notifies2 == []
    ctrl2.shutdown()
    db2.close()


def test_manual_preview_before_2200_does_not_affect_automatic_2200_schedule(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 15, 0, 0, tzinfo=IST)
    ctrl, db, clock, counter, _ = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)

    ctrl.on_verification_result(_ok_res(clock, []))
    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 0

    ctrl.force_show_reminder()
    assert ctrl.reminder_window.isVisible() is True
    assert counter.count == 1
    ctrl.reminder_window.close()
    assert ctrl.reminder_window.isVisible() is False

    # Before 22:00 ticks stay silent
    clock.set_time(datetime(2026, 12, 24, 21, 59, 0, tzinfo=IST))
    ctrl.evaluate_now()
    assert ctrl.reminder_window.isVisible() is False
    assert counter.count == 1

    # At 22:00 automatic reminder appears normally
    clock.set_time(datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST))
    ctrl.evaluate_now()
    assert ctrl.reminder_window.isVisible() is True
    assert counter.count == 2
    assert ctrl.last_decision.mode == ReminderMode.PENDING
    ctrl.shutdown()
    db.close()


def test_target_increase_and_username_change_scope_completion_ack(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    ctrl, db, clock, counter, notifies = _make_app(tmp_path, dt, target=1)
    qtbot.addWidget(ctrl.reminder_window)

    ctrl.on_verification_result(_ok_res(clock, []))
    s1 = _sub("101", "One", "one", clock.now_ist())
    ctrl.on_verification_result(_ok_res(clock, [s1]))
    assert len(notifies) == 1
    assert db.get_state("completion_ack:viranshj14:2026-12-24:1") is not None

    # Raise target 1 -> 2: reminder reopens; hitting 2/2 emits ONE new notification
    ctrl._on_settings_saved(
        AppSettings(username="ViranshJ14", reminder_time="22:00", daily_target=2)
    )
    assert ctrl.last_decision.mode == ReminderMode.PENDING
    assert ctrl.reminder_window.isVisible() is True
    s2 = _sub("102", "Two", "two", clock.now_ist())
    ctrl.on_verification_result(_ok_res(clock, [s1, s2]))
    assert len(notifies) == 2
    assert db.get_state("completion_ack:viranshj14:2026-12-24:2") is not None

    # Switch to new user with zero submissions -> pending, separate ack key
    ctrl._on_settings_saved(
        AppSettings(username="OtherUser", reminder_time="22:00", daily_target=1)
    )
    assert ctrl.last_decision.mode == ReminderMode.PENDING
    assert db.get_state("completion_ack:otheruser:2026-12-24:1") is None
    ctrl.shutdown()
    db.close()


def test_midnight_rollover_resets_for_new_day_and_carries_overdue(qtbot, tmp_path: Path):
    dt = datetime(2026, 12, 24, 23, 55, 0, tzinfo=IST)
    ctrl, db, clock, counter, _ = _make_app(tmp_path, dt)
    qtbot.addWidget(ctrl.reminder_window)

    ctrl.on_verification_result(_ok_res(clock, []))
    assert ctrl.reminder_window.isVisible() is True

    clock.set_time(datetime(2026, 12, 25, 0, 1, 0, tzinfo=IST))
    dec = ctrl.evaluate_now()
    assert dec.mode == ReminderMode.OVERDUE
    assert dec.overdue_from_date == date(2026, 12, 24)
    assert db.get_daily_record(date(2026, 12, 24)).status == DailyStatus.MISSED
    assert ctrl.reminder_window.isVisible() is True
    ctrl.shutdown()
    db.close()
