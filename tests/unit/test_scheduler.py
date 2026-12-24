"""Unit tests for the pure deterministic reminder state machine."""

from __future__ import annotations

from datetime import date, datetime

from leetcode_daily.core.clock import IST, FixedClock
from leetcode_daily.core.models import (
    AppSettings,
    DailyStatus,
    ProviderStatus,
    ReminderMode,
)
from leetcode_daily.core.scheduler import ReminderStateMachine


def _make_sm(
    now_ist: datetime,
    *,
    completed_dates: set[date] | None = None,
    reminder_time: str = "22:00",
    daily_target: int = 1,
) -> tuple[ReminderStateMachine, FixedClock]:
    clock = FixedClock(now_ist)
    settings = AppSettings(reminder_time=reminder_time, daily_target=daily_target)
    sm = ReminderStateMachine(
        settings=settings,
        completed_count_for_day={d: 1 for d in (completed_dates or set())},
    )
    return sm, clock


def test_before_2200_reminder_stays_hidden():
    now = datetime(2026, 12, 24, 21, 59, 59, tzinfo=IST)
    sm, clock = _make_sm(now)
    decision = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert decision.should_show_reminder is False
    assert decision.mode == ReminderMode.HIDDEN_BEFORE_TIME
    assert decision.should_poll_active is False


def test_at_2200_without_submission_shows_reminder_and_polls():
    now = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    decision = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert decision.should_show_reminder is True
    assert decision.mode == ReminderMode.PENDING
    assert decision.should_poll_active is True
    assert decision.is_overdue is False


def test_completed_before_2200_prevents_reminder():
    today = date(2026, 12, 24)
    now = datetime(2026, 12, 24, 22, 5, 0, tzinfo=IST)
    sm, clock = _make_sm(now, completed_dates={today})
    decision = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert decision.should_show_reminder is False
    assert decision.mode == ReminderMode.COMPLETED
    assert decision.should_poll_active is False


def test_completed_after_2200_triggers_dismiss_signal():
    now = datetime(2026, 12, 24, 22, 10, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    d1 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d1.should_show_reminder is True

    sm.set_completed_count(date(2026, 12, 24), 1)
    clock.advance(seconds=60)
    d2 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d2.should_show_reminder is False
    assert d2.mode == ReminderMode.COMPLETED
    assert d2.just_completed is True


def test_provider_unavailable_at_2200_shows_unavailable_state():
    now = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    decision = sm.evaluate(
        clock.now_ist(),
        provider_status=ProviderStatus.OFFLINE,
        last_check_ok=False,
    )
    assert decision.should_show_reminder is True
    assert decision.mode == ReminderMode.VERIFICATION_UNAVAILABLE
    assert decision.should_poll_active is True


def test_midnight_rollover_finalizes_missed_and_carries_overdue():
    now = datetime(2026, 12, 24, 23, 59, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    d1 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d1.should_show_reminder is True

    clock.advance(seconds=61)  # 2026-12-25 00:00:01 IST
    d2 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert len(d2.finalized_days) == 1
    assert d2.finalized_days[0].ist_date == date(2026, 12, 24)
    assert d2.finalized_days[0].status == DailyStatus.MISSED
    assert d2.should_show_reminder is True
    assert d2.is_overdue is True
    assert d2.overdue_from_date == date(2026, 12, 24)
    assert d2.mode == ReminderMode.OVERDUE

    # Submitting on the new day clears overdue for today, does NOT mark yesterday completed
    sm.set_completed_count(date(2026, 12, 25), 1)
    d3 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d3.should_show_reminder is False
    assert d3.is_overdue is False
    assert d3.just_completed is True


def test_midnight_rollover_without_evidence_finalizes_unavailable():
    now = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.UNAVAILABLE, last_check_ok=False)

    clock.advance(hours=2, minutes=1)  # 2026-12-25 00:01:00 IST
    d2 = sm.evaluate(
        clock.now_ist(),
        provider_status=ProviderStatus.UNAVAILABLE,
        last_check_ok=False,
    )
    assert len(d2.finalized_days) == 1
    assert d2.finalized_days[0].ist_date == date(2026, 12, 24)
    assert d2.finalized_days[0].status == DailyStatus.UNAVAILABLE
    assert d2.should_show_reminder is True
    assert d2.mode == ReminderMode.VERIFICATION_UNAVAILABLE
    assert d2.is_overdue is True


def test_late_login_after_2200_catches_up_immediately():
    now = datetime(2026, 12, 24, 23, 15, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    decision = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert decision.should_show_reminder is True
    assert decision.mode == ReminderMode.PENDING
    assert decision.needs_catch_up_check is False

    # First check before knowing provider status requests immediate catch-up
    sm2, clock2 = _make_sm(now)
    d_init = sm2.evaluate(
        clock2.now_ist(),
        provider_status=ProviderStatus.UNKNOWN,
        last_check_ok=False,
    )
    assert d_init.needs_catch_up_check is True


def test_sleep_resume_across_reminder_boundary_triggers_catch_up():
    now = datetime(2026, 12, 24, 21, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    # Simulate sleep from 21:00 to 22:30
    clock.advance(hours=1, minutes=30)
    decision = sm.evaluate(
        clock.now_ist(),
        provider_status=ProviderStatus.OK,
        last_check_ok=True,
        resumed_from_sleep=True,
    )
    assert decision.should_show_reminder is True
    assert decision.needs_catch_up_check is True


def test_snooze_temporarily_hides_reminder_only_when_enabled():
    now = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    sm.settings.snooze_enabled = True
    sm.snooze_until(clock.now_ist().replace(minute=15))
    d1 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d1.should_show_reminder is False
    assert d1.mode == ReminderMode.SNOOZED
    clock.advance(minutes=16)
    d2 = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d2.should_show_reminder is True
    assert d2.mode == ReminderMode.PENDING


def test_unexpired_snooze_preserved_across_midnight_rollover():
    now = datetime(2026, 12, 24, 23, 55, 0, tzinfo=IST)
    sm, clock = _make_sm(now)
    sm.settings.snooze_enabled = True
    sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    sm.snooze_until(datetime(2026, 12, 25, 0, 10, 0, tzinfo=IST))
    d_snoozed = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d_snoozed.mode == ReminderMode.SNOOZED

    clock.advance(minutes=6)  # 2026-12-25 00:01 IST (before 00:10 expiry)
    d_after = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d_after.mode == ReminderMode.SNOOZED
    assert d_after.should_show_reminder is False
    assert d_after.overdue_from_date == date(2026, 12, 24)

    clock.advance(minutes=10)  # 2026-12-25 00:11 IST (after expiry)
    d_expired = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    assert d_expired.mode == ReminderMode.OVERDUE
    assert d_expired.should_show_reminder is True


def test_bounded_history_saturation_prevents_false_missed_day():
    # Laptop checked Dec 22, then slept until Dec 25; API returned a full saturated
    # window whose oldest submission is Dec 24 (could have pushed Dec 22/23 off the cap).
    start = datetime(2026, 12, 22, 10, 0, 0, tzinfo=IST)
    sm, clock = _make_sm(start)
    sm.mark_check_result(date(2026, 12, 22), succeeded=True)
    sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)

    # Mark bounded API coverage starting Dec 24 only (Dec 22 & 23 unconfirmed)
    sm.record_api_history_coverage(oldest_submission_ist_date=date(2026, 12, 24), saturated=True)

    clock.set_time(datetime(2026, 12, 25, 10, 0, 0, tzinfo=IST))
    dec = sm.evaluate(clock.now_ist(), provider_status=ProviderStatus.OK, last_check_ok=True)
    by_day = {r.ist_date: r.status for r in dec.finalized_days}
    assert by_day[date(2026, 12, 22)] == DailyStatus.UNAVAILABLE
    assert by_day[date(2026, 12, 23)] == DailyStatus.UNAVAILABLE
    assert by_day[date(2026, 12, 24)] == DailyStatus.UNAVAILABLE
