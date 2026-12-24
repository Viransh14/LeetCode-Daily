"""Pure deterministic state machine for daily IST reminder scheduling."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from leetcode_daily.core.clock import IST, ensure_utc, parse_reminder_time
from leetcode_daily.core.models import (
    AppSettings,
    DailyRecord,
    DailyStatus,
    ProviderStatus,
    ReminderMode,
)


@dataclass(slots=True)
class SchedulerDecision:
    """Output of evaluating the reminder state machine at a given instant."""

    ist_date: date
    mode: ReminderMode
    should_show_reminder: bool
    should_poll_active: bool
    needs_catch_up_check: bool = False
    is_overdue: bool = False
    overdue_from_date: date | None = None
    just_completed: bool = False
    finalized_days: list[DailyRecord] = field(default_factory=list)
    next_reminder_ist: datetime | None = None
    status_message: str = ""


class ReminderStateMachine:
    """Deterministic state machine for 22:00 IST reminders and midnight rollover."""

    def __init__(
        self,
        settings: AppSettings,
        *,
        completed_count_for_day: dict[date, int] | None = None,
        successful_check_days: set[date] | None = None,
        initial_day: date | None = None,
        overdue_from_date: date | None = None,
    ) -> None:
        self.settings = settings
        self._completed_counts: dict[date, int] = dict(completed_count_for_day or {})
        self._successful_check_days: set[date] = set(successful_check_days or set())
        self._current_day: date | None = initial_day
        self._overdue_from_date: date | None = overdue_from_date
        self._reminder_was_visible: bool = overdue_from_date is not None
        self._completed_notified_keys: set[tuple[str, date, int]] = set()
        self._snoozed_until_utc: datetime | None = None
        self._startup_checked_for_day: date | None = None
        self._history_saturated: bool = False
        self._oldest_covered_date: date | None = None

    @property
    def current_day(self) -> date | None:
        return self._current_day

    @property
    def overdue_from_date(self) -> date | None:
        return self._overdue_from_date

    def update_settings(self, settings: AppSettings) -> None:
        self.settings = settings
        if not settings.snooze_enabled:
            self._snoozed_until_utc = None

    def replace_evidence(
        self,
        *,
        completed_count_for_day: dict[date, int],
        successful_check_days: set[date],
    ) -> None:
        """Replace cached completion counts and check evidence (e.g., on username switch)."""
        self._completed_counts = dict(completed_count_for_day)
        self._successful_check_days = set(successful_check_days)
        self._overdue_from_date = None
        self._reminder_was_visible = False
        self._snoozed_until_utc = None
        self._history_saturated = False
        self._oldest_covered_date = None

    def record_api_history_coverage(
        self,
        *,
        oldest_submission_ist_date: date | None,
        saturated: bool,
    ) -> None:
        """Track whether the bounded recent-submission API window could hide older completions."""
        self._history_saturated = bool(saturated)
        self._oldest_covered_date = oldest_submission_ist_date if saturated else None

    def set_completed_count(self, ist_date: date, count: int) -> None:
        self._completed_counts[ist_date] = max(0, count)

    def mark_check_result(self, ist_date: date, *, succeeded: bool) -> None:
        if succeeded:
            self._successful_check_days.add(ist_date)

    def snooze_until(self, until_dt: datetime) -> None:
        if self.settings.snooze_enabled:
            self._snoozed_until_utc = ensure_utc(until_dt)

    def clear_snooze(self) -> None:
        self._snoozed_until_utc = None

    def _completed_count(self, day: date) -> int:
        return self._completed_counts.get(day, 0)

    def _is_completed(self, day: date) -> bool:
        return self._completed_count(day) >= self.settings.daily_target

    def _reminder_dt_for_day(self, day: date) -> datetime:
        t = parse_reminder_time(self.settings.reminder_time)
        return datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=IST)

    def _finalize_day(self, day: date) -> DailyRecord:
        count = self._completed_count(day)
        if count >= self.settings.daily_target:
            status = DailyStatus.COMPLETED
            prov = ProviderStatus.OK
        elif (
            self._history_saturated
            and self._oldest_covered_date is not None
            and day <= self._oldest_covered_date
        ):
            # Bounded API window may have dropped older accepted submissions for this day
            status = DailyStatus.UNAVAILABLE
            prov = ProviderStatus.UNAVAILABLE
        elif day in self._successful_check_days:
            status = DailyStatus.MISSED
            prov = ProviderStatus.OK
        else:
            status = DailyStatus.UNAVAILABLE
            prov = ProviderStatus.UNAVAILABLE
        return DailyRecord(
            ist_date=day,
            target_count=self.settings.daily_target,
            completed_count=count,
            status=status,
            provider_status=prov,
            finalized=True,
        )

    def _handle_day_rollover(self, today: date) -> list[DailyRecord]:
        finalized: list[DailyRecord] = []
        if self._current_day is None:
            self._current_day = today
            return finalized

        if today <= self._current_day:
            return finalized

        cursor = self._current_day
        last_uncompleted: date | None = None
        while cursor < today:
            rec = self._finalize_day(cursor)
            finalized.append(rec)
            if rec.status != DailyStatus.COMPLETED:
                last_uncompleted = cursor
            cursor += timedelta(days=1)

        has_active_or_snoozed = (
            self._reminder_was_visible or self._snoozed_until_utc is not None
        )
        if has_active_or_snoozed and last_uncompleted is not None:
            self._overdue_from_date = last_uncompleted
        elif last_uncompleted is None:
            self._overdue_from_date = None

        self._current_day = today
        return finalized

    def evaluate(
        self,
        now_ist: datetime,
        *,
        provider_status: ProviderStatus = ProviderStatus.UNKNOWN,
        last_check_ok: bool = False,
        resumed_from_sleep: bool = False,
    ) -> SchedulerDecision:
        now_ist = now_ist.astimezone(IST)
        today = now_ist.date()
        now_utc = ensure_utc(now_ist)

        finalized = self._handle_day_rollover(today)
        if last_check_ok:
            self._successful_check_days.add(today)

        today_reminder_dt = self._reminder_dt_for_day(today)
        next_reminder = (
            today_reminder_dt
            if now_ist < today_reminder_dt
            else self._reminder_dt_for_day(today + timedelta(days=1))
        )

        # Completed for today
        if self._is_completed(today):
            ack_key = (
                self.settings.username.strip().lower(),
                today,
                self.settings.daily_target,
            )
            just_completed = ack_key not in self._completed_notified_keys and (
                self._reminder_was_visible or self._overdue_from_date is not None
            )
            self._completed_notified_keys.add(ack_key)
            self._reminder_was_visible = False
            self._overdue_from_date = None
            self._snoozed_until_utc = None
            return SchedulerDecision(
                ist_date=today,
                mode=ReminderMode.COMPLETED,
                should_show_reminder=False,
                should_poll_active=False,
                needs_catch_up_check=False,
                is_overdue=False,
                overdue_from_date=None,
                just_completed=just_completed,
                finalized_days=finalized,
                next_reminder_ist=next_reminder,
                status_message="Today's coding goal is complete.",
            )

        past_reminder_time = now_ist >= today_reminder_time_dt(today, self.settings.reminder_time)
        is_overdue = self._overdue_from_date is not None
        needs_catch_up = False

        if resumed_from_sleep or past_reminder_time and provider_status == ProviderStatus.UNKNOWN:
            needs_catch_up = True
        elif self._startup_checked_for_day != today and past_reminder_time:
            self._startup_checked_for_day = today
            if not last_check_ok and provider_status == ProviderStatus.UNKNOWN:
                needs_catch_up = True

        # Active reminder condition: past 22:00 IST OR overdue from previous night
        if not past_reminder_time and not is_overdue:
            self._reminder_was_visible = False
            return SchedulerDecision(
                ist_date=today,
                mode=ReminderMode.HIDDEN_BEFORE_TIME,
                should_show_reminder=False,
                should_poll_active=False,
                needs_catch_up_check=needs_catch_up,
                is_overdue=False,
                overdue_from_date=None,
                finalized_days=finalized,
                next_reminder_ist=next_reminder,
                status_message=f"Next reminder at {self.settings.reminder_time} IST.",
            )

        # Optional temporary snooze
        if (
            self.settings.snooze_enabled
            and self._snoozed_until_utc is not None
            and now_utc < self._snoozed_until_utc
        ):
            self._reminder_was_visible = False
            return SchedulerDecision(
                ist_date=today,
                mode=ReminderMode.SNOOZED,
                should_show_reminder=False,
                should_poll_active=True,
                needs_catch_up_check=needs_catch_up,
                is_overdue=is_overdue,
                overdue_from_date=self._overdue_from_date,
                finalized_days=finalized,
                next_reminder_ist=next_reminder,
                status_message="Reminder temporarily snoozed.",
            )

        self._snoozed_until_utc = None
        self._reminder_was_visible = True

        if provider_status in {
            ProviderStatus.OFFLINE,
            ProviderStatus.UNAVAILABLE,
            ProviderStatus.RATE_LIMITED,
            ProviderStatus.SCHEMA_ERROR,
            ProviderStatus.USER_NOT_FOUND,
        } and not last_check_ok:
            return SchedulerDecision(
                ist_date=today,
                mode=ReminderMode.VERIFICATION_UNAVAILABLE,
                should_show_reminder=True,
                should_poll_active=True,
                needs_catch_up_check=needs_catch_up,
                is_overdue=is_overdue,
                overdue_from_date=self._overdue_from_date,
                finalized_days=finalized,
                next_reminder_ist=next_reminder,
                status_message=(
                    "Automatic verification is currently unavailable. "
                    "We cannot confirm today's submission status right now."
                ),
            )

        if is_overdue:
            return SchedulerDecision(
                ist_date=today,
                mode=ReminderMode.OVERDUE,
                should_show_reminder=True,
                should_poll_active=True,
                needs_catch_up_check=needs_catch_up,
                is_overdue=True,
                overdue_from_date=self._overdue_from_date,
                finalized_days=finalized,
                next_reminder_ist=next_reminder,
                status_message=(
                    f"Previous day ({self._overdue_from_date}) was not completed. "
                    "Solve one accepted problem today to get back on track."
                ),
            )

        return SchedulerDecision(
            ist_date=today,
            mode=ReminderMode.PENDING,
            should_show_reminder=True,
            should_poll_active=True,
            needs_catch_up_check=needs_catch_up,
            is_overdue=False,
            overdue_from_date=None,
            finalized_days=finalized,
            next_reminder_ist=next_reminder,
            status_message="You haven't completed today's coding goal yet.",
        )


def today_reminder_time_dt(day: date, reminder_time: str) -> datetime:
    t = parse_reminder_time(reminder_time)
    return datetime(day.year, day.month, day.day, t.hour, t.minute, tzinfo=IST)
