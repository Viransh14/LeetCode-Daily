"""Integration tests for AppController end-to-end scheduling, verification, and exits."""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

from leetcode_daily.config import get_app_paths
from leetcode_daily.core.clock import IST, FixedClock
from leetcode_daily.core.models import (
    AcceptedSubmission,
    DailyStatus,
    ProviderStatus,
    ReminderMode,
    VerificationResult,
)
from leetcode_daily.services.controller import AppController
from leetcode_daily.storage.database import LocalDatabase


class FakeProvider:
    name = "fake_provider"

    def __init__(self, result: VerificationResult | None = None) -> None:
        self.result = result or VerificationResult(
            provider=self.name,
            status=ProviderStatus.OK,
            checked_at_utc=datetime(2026, 12, 24, 16, 30, 0, tzinfo=UTC),
            username="ViranshJ14",
            submissions=[],
        )

    def fetch_recent_accepted(self, username: str, limit: int = 20) -> VerificationResult:
        return self.result


def _make_controller(tmp_path: Path, now_ist: datetime, provider: FakeProvider | None = None):
    paths = get_app_paths(override_dir=tmp_path)
    paths.ensure_dirs()
    db = LocalDatabase(paths.db_path)
    clock = FixedClock(now_ist)
    ctrl = AppController(
        db=db,
        paths=paths,
        clock=clock,
        provider=provider or FakeProvider(),
        dismiss_delay_ms=50,
    )
    return ctrl, db, clock


def test_before_2200_starts_silent_without_showing_reminder(qtbot, tmp_path: Path):
    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 21, 30, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)
    res = VerificationResult(
        provider="fake_provider",
        status=ProviderStatus.OK,
        checked_at_utc=clock.now_utc(),
        username="ViranshJ14",
        submissions=[],
    )
    ctrl.on_verification_result(res)
    assert ctrl.reminder_window.isVisible() is False
    assert ctrl.last_decision.mode == ReminderMode.HIDDEN_BEFORE_TIME
    ctrl.shutdown()
    db.close()


def test_at_2200_incomplete_shows_reminder_and_accept_dismisses(qtbot, tmp_path: Path):
    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)

    # Checked OK, empty list -> shows reminder
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            submissions=[],
        )
    )
    assert ctrl.reminder_window.isVisible() is True
    assert ctrl.last_decision.mode == ReminderMode.PENDING

    # Now accepted submission arrives on 2026-12-24 22:05 IST
    clock.advance(minutes=5)
    sub = AcceptedSubmission(
        provider="fake_provider",
        submission_id="999",
        username="ViranshJ14",
        title="Valid Parentheses",
        title_slug="valid-parentheses",
        timestamp_utc=int(clock.now_utc().timestamp()),
    )
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            submissions=[sub],
        )
    )
    assert ctrl.last_decision.mode == ReminderMode.COMPLETED
    assert ctrl.last_decision.just_completed is True
    assert db.get_daily_record(date(2026, 12, 24)).status == DailyStatus.COMPLETED
    qtbot.waitUntil(lambda: not ctrl.reminder_window.isVisible(), timeout=1500)
    ctrl.shutdown()
    db.close()


def test_network_failure_shows_unavailable_never_marks_completed(qtbot, tmp_path: Path):
    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OFFLINE,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            error_message="Network unreachable",
        )
    )
    assert ctrl.reminder_window.isVisible() is True
    assert ctrl.last_decision.mode == ReminderMode.VERIFICATION_UNAVAILABLE
    rec = db.get_daily_record(date(2026, 12, 24))
    assert rec is None or rec.status != DailyStatus.COMPLETED
    ctrl.shutdown()
    db.close()


def test_emergency_exit_preserves_incomplete_and_logs_event(qtbot, tmp_path: Path):
    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 10, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)
    quit_called = []
    ctrl.set_on_quit(lambda: quit_called.append(True))

    confirmed = ctrl.request_emergency_exit(skip_confirm=True)
    assert confirmed is True
    assert quit_called == [True]
    assert len(db.list_emergency_exits()) == 1
    rec = db.get_daily_record(date(2026, 12, 24))
    assert rec is None or rec.status != DailyStatus.COMPLETED
    db.close()


def test_restart_preserves_verified_completion(qtbot, tmp_path: Path):
    ctrl1, db1, clock1 = _make_controller(tmp_path, datetime(2026, 12, 24, 18, 0, 0, tzinfo=IST))
    sub = AcceptedSubmission(
        provider="fake_provider",
        submission_id="777",
        username="ViranshJ14",
        title="Merge Intervals",
        title_slug="merge-intervals",
        timestamp_utc=int(clock1.now_utc().timestamp()),
    )
    ctrl1.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock1.now_utc(),
            username="ViranshJ14",
            submissions=[sub],
        )
    )
    ctrl1.shutdown()
    db1.close()

    # Reopen after 22:00 IST — reminder must stay hidden!
    ctrl2, db2, _ = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 30, 0, tzinfo=IST))
    qtbot.addWidget(ctrl2.reminder_window)
    decision = ctrl2.evaluate_now()
    assert decision.mode == ReminderMode.COMPLETED
    assert ctrl2.reminder_window.isVisible() is False
    ctrl2.shutdown()
    db2.close()


def test_switching_username_clears_old_account_completion_and_ignores_stale_result(
    qtbot, tmp_path: Path
):
    from leetcode_daily.core.models import AppSettings

    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 10, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)

    sub_a = AcceptedSubmission(
        provider="fake_provider",
        submission_id="a-1",
        username="ViranshJ14",
        title="Two Sum",
        title_slug="two-sum",
        timestamp_utc=int(clock.now_utc().timestamp()),
    )
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            submissions=[sub_a],
        )
    )
    assert ctrl.last_decision.mode == ReminderMode.COMPLETED

    # Switch to account B with no submissions
    ctrl._on_settings_saved(AppSettings(username="SecondUser", reminder_time="22:00"))
    assert ctrl.last_decision.mode != ReminderMode.COMPLETED

    # Late response for old username must be ignored
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            submissions=[sub_a],
        )
    )
    assert ctrl.last_decision.mode != ReminderMode.COMPLETED
    ctrl.shutdown()
    db.close()


def test_increasing_daily_target_after_completion_reopens_pending_state(qtbot, tmp_path: Path):
    from leetcode_daily.core.models import AppSettings

    ctrl, db, clock = _make_controller(tmp_path, datetime(2026, 12, 24, 22, 10, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)

    sub = AcceptedSubmission(
        provider="fake_provider",
        submission_id="tgt-1",
        username="ViranshJ14",
        title="Two Sum",
        title_slug="two-sum",
        timestamp_utc=int(clock.now_utc().timestamp()),
    )
    ctrl.on_verification_result(
        VerificationResult(
            provider="fake_provider",
            status=ProviderStatus.OK,
            checked_at_utc=clock.now_utc(),
            username="ViranshJ14",
            submissions=[sub],
        )
    )
    assert ctrl.last_decision.mode == ReminderMode.COMPLETED
    assert db.get_daily_record(date(2026, 12, 24)).status == DailyStatus.COMPLETED

    # Raise daily_target 1 -> 2
    ctrl._on_settings_saved(
        AppSettings(username="ViranshJ14", reminder_time="22:00", daily_target=2)
    )
    rec = db.get_daily_record(date(2026, 12, 24))
    assert rec.target_count == 2
    assert rec.completed_count == 1
    assert rec.status == DailyStatus.PENDING
    assert ctrl.last_decision.mode == ReminderMode.PENDING
    assert ctrl.reminder_window.isVisible() is True
    # Ensure previous completion dismiss timer (50ms) was cancelled and stays visible
    qtbot.wait(80)
    assert ctrl.reminder_window.isVisible() is True
    ctrl.shutdown()
    db.close()


def test_show_reminder_preview_does_not_mutate_production_completion_records(qtbot, tmp_path: Path):
    ctrl, db, _ = _make_controller(tmp_path, datetime(2026, 12, 24, 14, 0, 0, tzinfo=IST))
    qtbot.addWidget(ctrl.reminder_window)
    assert db.list_daily_records(limit=None) == []
    assert db.count_verified_submissions() == 0
    assert db.count_manual_submissions() == 0
    assert db.list_emergency_exits() == []

    ctrl.force_show_reminder()
    assert ctrl.reminder_window.isVisible() is True
    assert db.list_daily_records(limit=None) == []
    assert db.count_verified_submissions() == 0
    assert db.count_manual_submissions() == 0
    assert db.list_emergency_exits() == []

    # Closing the preview before 22:00 clears manual preview flag so it stays closed
    ctrl.reminder_window.close()
    assert ctrl.reminder_window.isVisible() is False
    ctrl.evaluate_now()
    assert ctrl.reminder_window.isVisible() is False
    ctrl.shutdown()
    db.close()


def test_startup_status_runner_emits_off_ui_thread(qtbot, monkeypatch):
    import threading

    from leetcode_daily.services.startup_worker import StartupStatusRunner
    from leetcode_daily.windows.startup import StartupStatus

    worker_threads: list[int] = []
    ui_thread = threading.get_ident()

    def fake_check():
        worker_threads.append(threading.get_ident())
        return StartupStatus(registered=True, task_name="LeetCodeDaily", state="Ready")

    runner = StartupStatusRunner(check_fn=fake_check)
    with qtbot.waitSignal(runner.status_ready, timeout=3000) as blocker:
        assert runner.trigger() is True
    status = blocker.args[0]
    assert status.registered is True
    assert worker_threads and worker_threads[0] != ui_thread
    runner.stop()
