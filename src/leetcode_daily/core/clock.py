"""Injectable clock abstractions and Asia/Kolkata timezone helpers."""

from __future__ import annotations

import time
from datetime import UTC, date, datetime, timedelta
from datetime import time as dt_time
from typing import Protocol
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def ensure_utc(dt: datetime) -> datetime:
    """Convert any datetime to timezone-aware UTC (naive assumed UTC)."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def to_ist_datetime(dt: datetime) -> datetime:
    """Convert any datetime to Asia/Kolkata."""
    return ensure_utc(dt).astimezone(IST)


def to_ist_date(dt: datetime) -> date:
    """Return the Asia/Kolkata calendar date for a datetime."""
    return to_ist_datetime(dt).date()


def timestamp_to_ist_datetime(epoch_seconds: int | float) -> datetime:
    """Convert a Unix epoch timestamp to Asia/Kolkata datetime."""
    return datetime.fromtimestamp(epoch_seconds, tz=UTC).astimezone(IST)


def parse_reminder_time(hh_mm: str) -> dt_time:
    """Parse an HH:MM 24-hour string into a datetime.time object."""
    parts = hh_mm.split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid reminder time: {hh_mm!r}")
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError(f"Reminder time out of range: {hh_mm!r}")
    return dt_time(hour=hour, minute=minute)


class Clock(Protocol):
    """Protocol for injectable time sources."""

    def now_utc(self) -> datetime: ...

    def now_ist(self) -> datetime: ...

    def today_ist(self) -> date: ...

    def monotonic(self) -> float: ...


class SystemClock:
    """Production clock backed by the operating system clock."""

    def now_utc(self) -> datetime:
        return datetime.now(UTC)

    def now_ist(self) -> datetime:
        return datetime.now(IST)

    def today_ist(self) -> date:
        return self.now_ist().date()

    def monotonic(self) -> float:
        return time.monotonic()


class FixedClock:
    """Deterministic clock for unit and integration tests."""

    def __init__(self, initial: datetime) -> None:
        self._utc = ensure_utc(initial)
        self._mono = 0.0

    def now_utc(self) -> datetime:
        return self._utc

    def now_ist(self) -> datetime:
        return self._utc.astimezone(IST)

    def today_ist(self) -> date:
        return self.now_ist().date()

    def monotonic(self) -> float:
        return self._mono

    def set_time(self, dt: datetime) -> None:
        new_utc = ensure_utc(dt)
        delta = (new_utc - self._utc).total_seconds()
        if delta > 0:
            self._mono += delta
        self._utc = new_utc

    def advance(
        self,
        *,
        days: int = 0,
        hours: int = 0,
        minutes: int = 0,
        seconds: float = 0.0,
    ) -> None:
        delta = timedelta(days=days, hours=hours, minutes=minutes, seconds=seconds)
        self._utc += delta
        self._mono += max(0.0, delta.total_seconds())


class OffsetClock:
    """Wall-clock-advancing fake clock anchored at a target start time."""

    def __init__(self, start_time: datetime) -> None:
        self._target_start = ensure_utc(start_time)
        self._real_start = time.monotonic()

    def _elapsed(self) -> float:
        return max(0.0, time.monotonic() - self._real_start)

    def now_utc(self) -> datetime:
        return self._target_start + timedelta(seconds=self._elapsed())

    def now_ist(self) -> datetime:
        return self.now_utc().astimezone(IST)

    def today_ist(self) -> date:
        return self.now_ist().date()

    def monotonic(self) -> float:
        return self._elapsed()
