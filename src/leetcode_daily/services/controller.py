"""Central application controller wiring scheduling, verification, DB, tray, and UI."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, Slot
from PySide6.QtWidgets import QApplication, QMessageBox

from leetcode_daily.config import (
    APP_NAME,
    DEFAULT_DISMISS_DELAY_MS,
    HEARTBEAT_INTERVAL_MS,
    SLEEP_GAP_SECONDS,
    AppPaths,
)
from leetcode_daily.core.clock import Clock, SystemClock, to_ist_datetime
from leetcode_daily.core.models import (
    AcceptedSubmission,
    AppSettings,
    DailyRecord,
    DailyStatus,
    ProviderHealth,
    ProviderStatus,
    VerificationResult,
    WindowPosition,
)
from leetcode_daily.core.scheduler import ReminderStateMachine, SchedulerDecision
from leetcode_daily.core.statistics import compute_statistics
from leetcode_daily.providers.base import SubmissionProvider
from leetcode_daily.providers.leetcode import BackoffPolicy, LeetCodeGraphQLProvider
from leetcode_daily.providers.manual import load_manual_evidence_file
from leetcode_daily.services.startup_worker import StartupStatusRunner
from leetcode_daily.services.verifier import VerificationRunner
from leetcode_daily.storage.database import LocalDatabase
from leetcode_daily.ui.dashboard_window import DashboardWindow
from leetcode_daily.ui.reminder_window import ReminderWindow
from leetcode_daily.ui.settings_dialog import SettingsDialog
from leetcode_daily.ui.theme import build_stylesheet
from leetcode_daily.ui.tray import AppSystemTray
from leetcode_daily.windows.startup import StartupStatus

logger = logging.getLogger(__name__)


class AppController(QObject):
    """Coordinates state machine, SQLite, background verifier, tray, and windows."""

    def __init__(
        self,
        *,
        db: LocalDatabase,
        paths: AppPaths,
        clock: Clock | None = None,
        provider: SubmissionProvider | None = None,
        app: QApplication | None = None,
        test_mode: bool = False,
        dismiss_delay_ms: int = DEFAULT_DISMISS_DELAY_MS,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._app = app
        self._db = db
        self._paths = paths
        self._clock: Clock = clock or SystemClock()
        self._provider: SubmissionProvider = provider or LeetCodeGraphQLProvider()
        self._test_mode = test_mode
        self._dismiss_delay_ms = dismiss_delay_ms

        self._settings = self._db.load_settings()
        self._backoff = BackoffPolicy(base_seconds=30, max_seconds=600)

        completed_map = self._db.get_completed_counts_map(username=self._settings.username)
        success_days = self._db.get_successful_check_days()
        self._sm = ReminderStateMachine(
            self._settings,
            completed_count_for_day=completed_map,
            successful_check_days=success_days,
            initial_day=self._clock.today_ist(),
        )

        self._account_generation = 0
        self._in_flight_generation: int | None = None
        self._in_flight_username: str | None = None

        stored_health = self._db.load_provider_health(
            getattr(self._provider, "name", "leetcode_graphql")
        )
        self._health = stored_health or ProviderHealth(
            provider=getattr(self._provider, "name", "leetcode_graphql"),
            status=ProviderStatus.UNKNOWN,
        )
        self._last_verified_submission: AcceptedSubmission | None = None
        self._last_check_ist: datetime | None = (
            to_ist_datetime(self._health.last_check_at_utc)
            if self._health.last_check_at_utc
            else None
        )
        self._last_heartbeat_wall_utc: datetime = self._clock.now_utc()
        self._last_decision: SchedulerDecision | None = None
        self._reminder_logged_visible: bool = False
        self._pending_startup_dialog: bool = False
        self._shutting_down: bool = False
        self._on_quit_callback = None

        # Background verifier and startup-status worker (zero UI-thread blocking)
        self._verifier = VerificationRunner(self._provider, parent=self)
        self._verifier.result_ready.connect(self.on_verification_result)
        self._verifier.busy_changed.connect(self._on_busy_changed)

        self._startup_runner = StartupStatusRunner(parent=self)
        self._startup_runner.status_ready.connect(self._on_startup_status_ready)

        # UI components
        self._reminder = ReminderWindow(reduced_motion=self._settings.reduced_motion)
        self._dashboard = DashboardWindow()
        self._settings_dialog: SettingsDialog | None = None
        self._tray = AppSystemTray(parent=self)

        # Timers (event-driven, zero busy waiting)
        self._heartbeat_timer = QTimer(self)
        self._heartbeat_timer.setInterval(HEARTBEAT_INTERVAL_MS)
        self._heartbeat_timer.timeout.connect(self._on_heartbeat)

        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(self._settings.verification_interval_seconds * 1000)
        self._poll_timer.timeout.connect(self._on_poll_tick)

        self._dismiss_timer = QTimer(self)
        self._dismiss_timer.setSingleShot(True)
        self._dismiss_timer.timeout.connect(self._reminder.hide_with_motion)

        self._wire_signals()
        self._apply_theme(self._settings.theme)

    @property
    def settings(self) -> AppSettings:
        return self._settings

    @property
    def reminder_window(self) -> ReminderWindow:
        return self._reminder

    @property
    def dashboard_window(self) -> DashboardWindow:
        return self._dashboard

    @property
    def tray(self) -> AppSystemTray:
        return self._tray

    @property
    def last_decision(self) -> SchedulerDecision | None:
        return self._last_decision

    def set_on_quit(self, callback) -> None:
        self._on_quit_callback = callback

    def _wire_signals(self) -> None:
        self._reminder.check_now_requested.connect(self.check_now)
        self._reminder.settings_requested.connect(self.open_settings)
        self._reminder.dashboard_requested.connect(self.open_dashboard)
        self._reminder.emergency_exit_requested.connect(self.request_emergency_exit)
        self._reminder.position_changed.connect(self._on_position_changed)
        self._reminder.closed_by_user.connect(self._on_preview_closed)

        self._dashboard.check_now_requested.connect(self.check_now)
        self._dashboard.settings_requested.connect(self.open_settings)
        self._dashboard.show_reminder_requested.connect(self.force_show_reminder)

        self._tray.open_dashboard_requested.connect(self.open_dashboard)
        self._tray.check_now_requested.connect(self.check_now)
        self._tray.show_reminder_requested.connect(self.force_show_reminder)
        self._tray.settings_requested.connect(self.open_settings)
        self._tray.startup_status_requested.connect(self._show_startup_status_dialog)
        self._tray.emergency_exit_requested.connect(self.request_emergency_exit)

    def _apply_theme(self, theme: str) -> None:
        if self._app is not None:
            self._app.setStyleSheet(build_stylesheet(theme))

    def start(self, *, open_dashboard: bool = False, show_reminder: bool = False) -> None:
        """Start tray, timers, initial evaluation, and startup verification check."""
        self._tray.show()
        self._heartbeat_timer.start()
        self.evaluate_now(resumed_from_sleep=False)
        # Perform one startup check (no recurring polling before reminder time)
        self.check_now()

        if show_reminder:
            self.force_show_reminder()
        if open_dashboard:
            self.open_dashboard()

    @Slot()
    def _on_heartbeat(self) -> None:
        now_utc = self._clock.now_utc()
        gap = (now_utc - self._last_heartbeat_wall_utc).total_seconds()
        self._last_heartbeat_wall_utc = now_utc
        resumed = gap > SLEEP_GAP_SECONDS or gap < -30.0
        if resumed:
            logger.info("Detected sleep/resume or clock jump (gap=%.1fs).", gap)
        self.evaluate_now(resumed_from_sleep=resumed)

    @Slot()
    def handle_system_resume(self) -> None:
        logger.info("Received native Windows resume event.")
        self._last_heartbeat_wall_utc = self._clock.now_utc()
        self.evaluate_now(resumed_from_sleep=True)
        self.check_now()

    @Slot()
    def handle_time_change(self) -> None:
        logger.info("Received native Windows time-change event.")
        self._last_heartbeat_wall_utc = self._clock.now_utc()
        self.evaluate_now(resumed_from_sleep=True)

    @Slot()
    def _on_poll_tick(self) -> None:
        now_utc = self._clock.now_utc()
        if self._health.backoff_until_utc is not None and now_utc < self._health.backoff_until_utc:
            logger.debug(
                "Skipping poll due to active backoff until %s.",
                self._health.backoff_until_utc,
            )
            return
        self.check_now()

    @Slot()
    def check_now(self) -> bool:
        """Trigger an asynchronous submission verification check."""
        if self._shutting_down:
            return False
        started = self._verifier.trigger(self._settings.username, limit=20)
        if started:
            self._in_flight_generation = self._account_generation
            self._in_flight_username = self._settings.username
        return started

    @Slot(bool)
    def _on_busy_changed(self, busy: bool) -> None:
        self._reminder.set_checking(busy)

    @Slot(object)
    def on_verification_result(self, result: object) -> None:
        """Process a background VerificationResult on the UI thread."""
        if not isinstance(result, VerificationResult):
            return

        # Discard stale in-flight responses if the user switched accounts mid-request
        if (
            self._in_flight_generation is not None
            and self._in_flight_generation != self._account_generation
        ) or (
            result.username.strip().lower() != self._settings.username.strip().lower()
        ):
            logger.info("Ignoring stale verification result for '%s'.", result.username)
            return

        now_utc = self._clock.now_utc()
        today = self._clock.today_ist()
        self._last_check_ist = to_ist_datetime(result.checked_at_utc)

        if result.status == ProviderStatus.OK:
            self._health = ProviderHealth(
                provider=result.provider,
                status=ProviderStatus.OK,
                last_check_at_utc=result.checked_at_utc,
                last_success_at_utc=result.checked_at_utc,
                last_error=None,
                consecutive_failures=0,
                backoff_until_utc=None,
                rate_limit_retry_after_seconds=None,
            )
            self._db.save_provider_health(self._health)
            self._sm.mark_check_result(today, succeeded=True)

            target_user = self._settings.username.strip().lower()
            newest_today: AcceptedSubmission | None = None
            oldest_date_seen = None
            for sub in result.submissions:
                if sub.username.strip().lower() != target_user:
                    continue
                if sub.ist_date > today:
                    continue
                if oldest_date_seen is None or sub.ist_date < oldest_date_seen:
                    oldest_date_seen = sub.ist_date
                self._db.record_verified_submission(sub, target_count=self._settings.daily_target)
                if sub.ist_date == today and (
                    newest_today is None or sub.timestamp_utc > newest_today.timestamp_utc
                ):
                    newest_today = sub

            # Inform scheduler if the bounded recent-submission list hit its cap (20)
            self._sm.record_api_history_coverage(
                oldest_submission_ist_date=oldest_date_seen,
                saturated=len(result.submissions) >= 20,
            )

            completed_map = self._db.get_completed_counts_map(username=self._settings.username)
            today_count = completed_map.get(today, 0)
            self._sm.set_completed_count(today, today_count)
            for d, cnt in completed_map.items():
                self._sm.set_completed_count(d, cnt)

            if newest_today is not None:
                self._last_verified_submission = newest_today

            self._db.upsert_daily_record(
                DailyRecord(
                    ist_date=today,
                    target_count=self._settings.daily_target,
                    completed_count=today_count,
                    status=(
                        DailyStatus.COMPLETED
                        if today_count >= self._settings.daily_target
                        else DailyStatus.PENDING
                    ),
                    provider_status=ProviderStatus.OK,
                    last_verified_at_utc=now_utc,
                    finalized=False,
                )
            )
        else:
            failures = self._health.consecutive_failures + 1
            delay = self._backoff.next_delay_seconds(
                failures, retry_after_seconds=result.retry_after_seconds
            )
            self._health = ProviderHealth(
                provider=result.provider,
                status=result.status,
                last_check_at_utc=result.checked_at_utc,
                last_success_at_utc=self._health.last_success_at_utc,
                last_error=result.error_message,
                consecutive_failures=failures,
                backoff_until_utc=now_utc + timedelta(seconds=delay),
                rate_limit_retry_after_seconds=result.retry_after_seconds,
            )
            self._db.save_provider_health(self._health)
            logger.warning(
                "Verification failed (%s, consecutive=%d, backoff=%ds): %s",
                result.status.value,
                failures,
                delay,
                result.error_message,
            )

        self.evaluate_now(resumed_from_sleep=False)

    def evaluate_now(self, *, resumed_from_sleep: bool = False) -> SchedulerDecision:
        """Evaluate state machine, persist finalized days, and update UI/timers."""
        now_ist = self._clock.now_ist()
        today = now_ist.date()

        last_ok = (
            self._health.status == ProviderStatus.OK
            and self._health.last_success_at_utc is not None
            and to_ist_datetime(self._health.last_success_at_utc).date() == today
        )
        decision = self._sm.evaluate(
            now_ist,
            provider_status=self._health.status,
            last_check_ok=last_ok,
            resumed_from_sleep=resumed_from_sleep,
        )
        self._last_decision = decision

        # Persist any days finalized at midnight rollover
        for rec in decision.finalized_days:
            self._db.upsert_daily_record(rec)
            self._db.record_reminder_event(
                ist_date=rec.ist_date,
                event_type="day_finalized",
                detail=f"status={rec.status.value}",
                occurred_at_utc=self._clock.now_utc(),
            )

        # Manage active polling timer: poll ONLY while reminder is active
        if decision.should_poll_active:
            target_ms = self._settings.verification_interval_seconds * 1000
            if self._poll_timer.interval() != target_ms:
                self._poll_timer.setInterval(target_ms)
            if not self._poll_timer.isActive():
                self._poll_timer.start()
        elif self._poll_timer.isActive():
            self._poll_timer.stop()

        if decision.needs_catch_up_check and not self._verifier.is_running:
            self.check_now()

        # Stats for reminder & dashboard (lifetime records, never capped at 365)
        records = self._db.list_daily_records(limit=None)
        stats = compute_statistics(
            records,
            today=today,
            total_verified_submissions=self._db.count_verified_submissions(
                username=self._settings.username
            ),
            total_manual_submissions=self._db.count_manual_submissions(
                username=self._settings.username
            ),
        )
        today_count = self._db.get_completed_counts_map(username=self._settings.username).get(
            today, 0
        )

        self._reminder.set_reduced_motion(self._settings.reduced_motion)
        self._reminder.update_state(
            username=self._settings.username,
            ist_date=today,
            mode=decision.mode,
            completed_count=today_count,
            target_count=self._settings.daily_target,
            current_streak=stats.current_streak,
            longest_streak=stats.longest_streak,
            last_check_ist=self._last_check_ist,
            provider_status=self._health.status,
            provider_detail=self._health.last_error or "",
            status_message=decision.status_message,
            overdue_from_date=decision.overdue_from_date,
            verified_submission=self._last_verified_submission,
        )

        self._tray.update_status(
            mode=decision.mode,
            provider_status=self._health.status,
            reminder_time=self._settings.reminder_time,
        )

        if decision.just_completed:
            self._dismiss_timer.stop()
            self._reminder.set_manual_preview(False)
            self._reminder_logged_visible = False
            already_acked = self._db.is_completion_acknowledged(
                self._settings.username,
                today,
                self._settings.daily_target,
            )
            if not already_acked:
                self._db.acknowledge_completion(
                    self._settings.username,
                    today,
                    self._settings.daily_target,
                    occurred_at_utc=self._clock.now_utc(),
                )
                is_manual = (
                    self._last_verified_submission is not None
                    and self._last_verified_submission.source == "manual_import"
                )
                self._db.record_reminder_event(
                    ist_date=today,
                    event_type="completed_imported" if is_manual else "completed_verified",
                    detail=(
                        self._last_verified_submission.title
                        if self._last_verified_submission
                        else "accepted"
                    ),
                    occurred_at_utc=self._clock.now_utc(),
                )
                if self._last_verified_submission is not None:
                    prefix = "Imported" if is_manual else "Accepted"
                    title = f"{prefix}: {self._last_verified_submission.title}"
                else:
                    title = "Daily Goal Completed!"
                self._tray.notify(
                    APP_NAME,
                    f"{title} ({today_count}/{self._settings.daily_target})",
                )
                if self._reminder.isVisible():
                    self._dismiss_timer.start(self._dismiss_delay_ms)
            elif self._reminder.isVisible() and not self._reminder.is_manual_preview:
                self._reminder.hide_with_motion()
        elif decision.should_show_reminder:
            self._dismiss_timer.stop()
            self._reminder.set_manual_preview(False)
            saved_pos = self._db.load_window_position()
            self._reminder.show_with_motion(saved_pos)
            if not self._reminder_logged_visible:
                self._reminder_logged_visible = True
                self._db.record_reminder_event(
                    ist_date=today,
                    event_type="reminder_shown",
                    detail=decision.mode.value,
                    occurred_at_utc=self._clock.now_utc(),
                )
        else:
            # Never automatically show or reopen when completed / before 22:00 / snoozed.
            # If the user explicitly opened a manual preview, leave it alone until they close it.
            self._reminder_logged_visible = False
            if (
                self._reminder.isVisible()
                and not self._reminder.is_manual_preview
                and not self._dismiss_timer.isActive()
            ):
                self._reminder.hide_with_motion()

        if self._dashboard.isVisible():
            self._refresh_dashboard(
                stats=stats,
                records=records,
                next_reminder=decision.next_reminder_ist,
            )

        return decision

    def _refresh_dashboard(self, *, stats=None, records=None, next_reminder=None) -> None:
        today = self._clock.today_ist()
        if records is None:
            records = self._db.list_daily_records(limit=None)
        if stats is None:
            stats = compute_statistics(
                records,
                today=today,
                total_verified_submissions=self._db.count_verified_submissions(
                    username=self._settings.username
                ),
                total_manual_submissions=self._db.count_manual_submissions(
                    username=self._settings.username
                ),
            )
        if next_reminder is None and self._last_decision is not None:
            next_reminder = self._last_decision.next_reminder_ist
        self._dashboard.refresh(
            username=self._settings.username,
            stats=stats,
            recent_submissions=self._db.list_recent_submissions(
                limit=25, username=self._settings.username
            ),
            daily_records=records[:30],
            provider_health=self._health,
            next_reminder_ist=next_reminder,
        )

    @Slot()
    def open_dashboard(self) -> None:
        self._refresh_dashboard()
        self._dashboard.show()
        self._dashboard.raise_()
        self._dashboard.activateWindow()

    @Slot()
    def _on_preview_closed(self) -> None:
        # Cancel any pending completion auto-hide timer so a closed popup stays permanently closed
        self._dismiss_timer.stop()
        self._reminder.set_manual_preview(False)

    @Slot()
    def force_show_reminder(self) -> None:
        """Open a one-time manual preview without mutating automatic scheduling or DB state."""
        self._dismiss_timer.stop()
        self._reminder.set_manual_preview(True)
        saved_pos = self._db.load_window_position()
        self._reminder.place_safely(saved_pos)
        self._reminder.show_with_motion(saved_pos)

    @Slot()
    def open_settings(self) -> None:
        checking = StartupStatus(registered=False, task_name="LeetCodeDaily", state="Checking...")
        dlg = SettingsDialog(self._settings, startup_status=checking)
        dlg.settings_saved.connect(self._on_settings_saved)
        dlg.export_csv_requested.connect(self._on_export_csv)
        dlg.export_json_requested.connect(self._on_export_json)
        dlg.import_evidence_requested.connect(self._on_import_evidence)
        dlg.reset_position_requested.connect(self._on_reset_position)
        dlg.emergency_exit_requested.connect(self.request_emergency_exit)
        dlg.startup_refresh_requested.connect(self._request_startup_refresh)
        self._settings_dialog = dlg
        self._request_startup_refresh()
        dlg.exec()
        self._settings_dialog = None

    @Slot()
    def _request_startup_refresh(self) -> None:
        if self._settings_dialog is not None:
            self._settings_dialog.set_startup_status(
                StartupStatus(registered=False, task_name="LeetCodeDaily", state="Checking...")
            )
        self._startup_runner.trigger()

    @Slot(object)
    def _on_startup_status_ready(self, status: object) -> None:
        if not isinstance(status, StartupStatus):
            return
        if self._settings_dialog is not None:
            self._settings_dialog.set_startup_status(status)
        if self._pending_startup_dialog:
            self._pending_startup_dialog = False
            msg = (
                f"Task Name: {status.task_name}\n"
                f"Registered: {'Yes' if status.registered else 'No'}\n"
                f"State: {status.state}\n"
                f"Action: {status.action or '(none)'}"
            )
            if status.detail:
                msg += f"\nDetail: {status.detail}"
            QMessageBox.information(None, f"{APP_NAME} — Startup Status", msg)

    @Slot(object)
    def _on_settings_saved(self, new_settings: object) -> None:
        if not isinstance(new_settings, AppSettings):
            return
        old_username = self._settings.username.strip().lower()
        old_target = self._settings.daily_target
        self._settings = new_settings
        self._db.save_settings(new_settings)
        self._sm.update_settings(new_settings)
        if new_settings.username.strip().lower() != old_username:
            self._account_generation += 1
            self._last_verified_submission = None
            self._health = ProviderHealth(
                provider=getattr(self._provider, "name", "leetcode_graphql"),
                status=ProviderStatus.UNKNOWN,
            )
            self._last_check_ist = None
            self._sm.replace_evidence(
                completed_count_for_day=self._db.get_completed_counts_map(
                    username=new_settings.username
                ),
                successful_check_days=set(),
            )
            self.check_now()
        if (
            new_settings.daily_target != old_target
            or new_settings.username.strip().lower() != old_username
        ):
            self._db.reconcile_daily_target(
                ist_date=self._clock.today_ist(),
                target_count=new_settings.daily_target,
                username=new_settings.username,
            )
        self._poll_timer.setInterval(new_settings.verification_interval_seconds * 1000)
        self._apply_theme(new_settings.theme)
        self.evaluate_now(resumed_from_sleep=False)

    @Slot(object)
    def _on_position_changed(self, pos: object) -> None:
        if isinstance(pos, WindowPosition):
            self._db.save_window_position(pos)

    @Slot()
    def _on_reset_position(self) -> None:
        self._reminder.place_safely(None)
        scr = self._reminder.screen()
        self._db.save_window_position(
            WindowPosition(
                x=self._reminder.x(),
                y=self._reminder.y(),
                screen_name=scr.name() if scr else None,
            )
        )

    @Slot(object)
    def _on_export_csv(self, path: object) -> None:
        if isinstance(path, Path):
            self._db.export_csv(path)
            self._tray.notify(APP_NAME, f"Exported CSV to {path.name}")

    @Slot(object)
    def _on_export_json(self, path: object) -> None:
        if isinstance(path, Path):
            self._db.export_json(path)
            self._tray.notify(APP_NAME, f"Exported JSON to {path.name}")

    @Slot(object)
    def _on_import_evidence(self, path: object) -> None:
        if not isinstance(path, Path):
            return
        try:
            imported = load_manual_evidence_file(path, expected_username=self._settings.username)
        except Exception as exc:
            QMessageBox.warning(None, "Import Failed", str(exc))
            return
        inserted = 0
        today = self._clock.today_ist()
        newest_manual: AcceptedSubmission | None = None
        for sub in imported:
            if self._db.record_verified_submission(sub, target_count=self._settings.daily_target):
                inserted += 1
                if sub.ist_date == today and (
                    newest_manual is None or sub.timestamp_utc > newest_manual.timestamp_utc
                ):
                    newest_manual = sub
        if newest_manual is not None and (
            self._last_verified_submission is None
            or self._last_verified_submission.source == "manual_import"
        ):
            self._last_verified_submission = newest_manual
        completed_map = self._db.get_completed_counts_map(username=self._settings.username)
        for d, cnt in completed_map.items():
            self._sm.set_completed_count(d, cnt)
        self.evaluate_now(resumed_from_sleep=False)
        QMessageBox.information(
            None,
            "Evidence Imported",
            f"Imported {inserted} new accepted submission(s) from {path.name}.\n"
            "Imported entries are labeled as unverified manual imports until confirmed online.",
        )

    @Slot()
    def _show_startup_status_dialog(self) -> None:
        self._pending_startup_dialog = True
        self._startup_runner.trigger()

    @Slot()
    def request_emergency_exit(self, *, skip_confirm: bool = False) -> bool:
        """Confirm and perform a clean emergency exit without marking today completed."""
        if not skip_confirm:
            reply = QMessageBox.question(
                None,
                f"{APP_NAME} — Emergency Exit",
                "Exit LeetCode Daily for this session?\n\n"
                "• Today's goal will NOT be marked completed.\n"
                "• All settings and history are preserved.\n"
                "• Normal operation resumes on your next launch or Windows login.",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.No,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return False

        self.perform_emergency_exit(reason="user_confirmed")
        return True

    def perform_emergency_exit(self, *, reason: str = "user_confirmed") -> None:
        """Record exit event, stop workers cleanly, and terminate normally."""
        if self._shutting_down:
            return
        self._shutting_down = True
        today = self._clock.today_ist()
        self._db.record_emergency_exit(
            ist_date=today,
            reason=reason,
            occurred_at_utc=self._clock.now_utc(),
        )
        logger.info("Emergency exit executed (reason=%s).", reason)
        self.shutdown()
        if self._on_quit_callback is not None:
            self._on_quit_callback()

    def shutdown(self) -> None:
        """Stop timers, background threads, tray, and windows safely."""
        self._heartbeat_timer.stop()
        self._poll_timer.stop()
        self._dismiss_timer.stop()
        self._verifier.stop(timeout_ms=2500)
        self._startup_runner.stop(timeout_ms=2500)
        self._reminder.allow_programmatic_close()
        self._reminder.close()
        self._dashboard.close()
        self._tray.hide()
