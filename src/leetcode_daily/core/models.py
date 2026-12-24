"""Validated Pydantic domain models for LeetCode Daily."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from leetcode_daily.config import (
    DEFAULT_DAILY_TARGET,
    DEFAULT_REMINDER_TIME,
    DEFAULT_TIMEZONE,
    DEFAULT_USERNAME,
    DEFAULT_VERIFICATION_INTERVAL_SECONDS,
)
from leetcode_daily.core.clock import timestamp_to_ist_datetime

_USERNAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,50}$")
_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class DailyStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    MISSED = "missed"
    UNAVAILABLE = "unavailable"


class ProviderStatus(StrEnum):
    UNKNOWN = "unknown"
    OK = "ok"
    OFFLINE = "offline"
    RATE_LIMITED = "rate_limited"
    UNAVAILABLE = "unavailable"
    USER_NOT_FOUND = "user_not_found"
    SCHEMA_ERROR = "schema_error"


class ReminderMode(StrEnum):
    HIDDEN_BEFORE_TIME = "hidden_before_time"
    PENDING = "pending"
    OVERDUE = "overdue"
    VERIFICATION_UNAVAILABLE = "verification_unavailable"
    COMPLETED = "completed"
    SNOOZED = "snoozed"


class AppSettings(BaseModel):
    """Persisted user settings with fixed approved defaults."""

    model_config = ConfigDict(validate_assignment=True)

    username: str = Field(default=DEFAULT_USERNAME)
    timezone: str = Field(default=DEFAULT_TIMEZONE)
    reminder_time: str = Field(default=DEFAULT_REMINDER_TIME)
    daily_target: int = Field(default=DEFAULT_DAILY_TARGET, ge=1, le=20)
    verification_interval_seconds: int = Field(
        default=DEFAULT_VERIFICATION_INTERVAL_SECONDS,
        ge=15,
        le=600,
    )
    start_on_login: bool = True
    notification_sound: bool = True
    snooze_enabled: bool = False
    snooze_minutes: int = Field(default=15, ge=5, le=120)
    theme: str = Field(default="dark")
    reduced_motion: bool = False
    desktop_shortcut: bool = False

    @field_validator("username")
    @classmethod
    def _validate_username(cls, value: str) -> str:
        stripped = value.strip()
        if not _USERNAME_RE.match(stripped):
            raise ValueError("Username must be 1-50 chars of letters, digits, '_' or '-'.")
        return stripped

    @field_validator("reminder_time")
    @classmethod
    def _validate_reminder_time(cls, value: str) -> str:
        if not _TIME_RE.match(value.strip()):
            raise ValueError("Reminder time must use 24-hour HH:MM format.")
        return value.strip()

    @field_validator("theme")
    @classmethod
    def _validate_theme(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"dark", "light"}:
            raise ValueError("Theme must be 'dark' or 'light'.")
        return normalized


class AcceptedSubmission(BaseModel):
    """Normalized accepted-submission evidence."""

    model_config = ConfigDict(frozen=True)

    provider: str = Field(min_length=1)
    submission_id: str = Field(min_length=1)
    username: str = Field(min_length=1)
    title: str = Field(min_length=1)
    title_slug: str = Field(min_length=1)
    timestamp_utc: int = Field(gt=0)
    source: str = Field(default="provider_verified")
    imported_at_utc: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @computed_field
    @property
    def ist_date(self) -> date:
        return timestamp_to_ist_datetime(self.timestamp_utc).date()

    @computed_field
    @property
    def submitted_at_ist(self) -> datetime:
        return timestamp_to_ist_datetime(self.timestamp_utc)

    @computed_field
    @property
    def problem_url(self) -> str:
        return f"https://leetcode.com/problems/{self.title_slug}/"


class DailyRecord(BaseModel):
    """Per-IST-day completion status."""

    ist_date: date
    target_count: int = Field(default=1, ge=1)
    completed_count: int = Field(default=0, ge=0)
    status: DailyStatus = DailyStatus.PENDING
    provider_status: ProviderStatus = ProviderStatus.UNKNOWN
    last_verified_at_utc: datetime | None = None
    finalized: bool = False


class ProviderHealth(BaseModel):
    """Health metadata for a submission verification provider."""

    provider: str
    status: ProviderStatus = ProviderStatus.UNKNOWN
    last_check_at_utc: datetime | None = None
    last_success_at_utc: datetime | None = None
    last_error: str | None = None
    consecutive_failures: int = 0
    backoff_until_utc: datetime | None = None
    rate_limit_retry_after_seconds: int | None = None


class VerificationResult(BaseModel):
    """Outcome of a single provider verification call."""

    provider: str
    status: ProviderStatus
    checked_at_utc: datetime
    username: str
    submissions: list[AcceptedSubmission] = Field(default_factory=list)
    error_message: str | None = None
    retry_after_seconds: int | None = None


class WindowPosition(BaseModel):
    """Persisted reminder window screen coordinates."""

    x: int
    y: int
    screen_name: str | None = None


class EmergencyExitEvent(BaseModel):
    """Audit record for an explicit user-confirmed emergency exit."""

    id: int | None = None
    ist_date: date
    occurred_at_utc: datetime
    reason: str = "user_confirmed"


class ReminderEvent(BaseModel):
    """Audit log entry for reminder lifecycle transitions."""

    id: int | None = None
    ist_date: date
    event_type: str
    detail: str = ""
    occurred_at_utc: datetime


class HeatmapCell(BaseModel):
    """Single day cell in the dashboard calendar heatmap."""

    ist_date: date
    status: DailyStatus
    completed_count: int
    in_history_window: bool


class DashboardStats(BaseModel):
    """Computed, strictly honest dashboard statistics."""

    current_streak: int
    longest_streak: int
    completed_days: int
    missed_days: int
    unavailable_days: int
    monthly_completion_rate: float
    total_verified_submissions: int
    total_manual_submissions: int = 0
    has_incomplete_history: bool
    heatmap: list[HeatmapCell]
