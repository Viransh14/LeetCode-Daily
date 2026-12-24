"""Unit tests for IST timezone conversion and injectable clocks."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

from leetcode_daily.core.clock import IST, FixedClock, OffsetClock, to_ist_date, to_ist_datetime


def test_utc_to_ist_same_day():
    # 2026-12-24 16:30:00 UTC == 2026-12-24 22:00:00 IST
    utc = datetime(2026, 12, 24, 16, 30, 0, tzinfo=UTC)
    ist = to_ist_datetime(utc)
    assert ist.tzinfo == IST
    assert ist.hour == 22
    assert ist.minute == 0
    assert to_ist_date(utc) == date(2026, 12, 24)


def test_utc_to_ist_crosses_midnight():
    # 2026-12-24 18:30:00 UTC == 2026-12-25 00:00:00 IST
    utc = datetime(2026, 12, 24, 18, 30, 0, tzinfo=UTC)
    assert to_ist_date(utc) == date(2026, 12, 25)
    before = datetime(2026, 12, 24, 18, 29, 59, tzinfo=UTC)
    assert to_ist_date(before) == date(2026, 12, 24)


def test_fixed_clock_advance():
    start = datetime(2026, 12, 24, 21, 59, 0, tzinfo=IST)
    clock = FixedClock(start)
    assert clock.now_ist() == start
    assert clock.today_ist() == date(2026, 12, 24)
    clock.advance(seconds=60)
    assert clock.now_ist().hour == 22
    assert clock.now_ist().minute == 0
    assert clock.monotonic() == 60.0


def test_fixed_clock_accepts_naive_as_utc():
    naive = datetime(2026, 12, 24, 16, 30, 0)
    clock = FixedClock(naive)
    assert clock.now_utc() == datetime(2026, 12, 24, 16, 30, 0, tzinfo=UTC)
    assert clock.now_ist().hour == 22


def test_offset_clock_tracks_target_time():
    target = datetime(2026, 12, 24, 22, 0, 0, tzinfo=IST)
    clock = OffsetClock(target)
    diff = abs((clock.now_ist() - target).total_seconds())
    assert diff < timedelta(seconds=5).total_seconds()
