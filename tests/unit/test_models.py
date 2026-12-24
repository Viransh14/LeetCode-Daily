"""Unit tests for Pydantic domain models."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError

from leetcode_daily.core.models import (
    AcceptedSubmission,
    AppSettings,
    DailyRecord,
    DailyStatus,
    ProviderStatus,
)


def test_default_settings_match_fixed_requirements():
    settings = AppSettings()
    assert settings.username == "ViranshJ14"
    assert settings.timezone == "Asia/Kolkata"
    assert settings.reminder_time == "22:00"
    assert settings.daily_target == 1
    assert settings.verification_interval_seconds == 60
    assert settings.start_on_login is True
    assert settings.snooze_enabled is False
    assert settings.theme == "dark"


def test_settings_reject_invalid_reminder_time_and_interval():
    with pytest.raises(ValidationError):
        AppSettings(reminder_time="25:00")
    with pytest.raises(ValidationError):
        AppSettings(reminder_time="10pm")
    with pytest.raises(ValidationError):
        AppSettings(verification_interval_seconds=5)
    with pytest.raises(ValidationError):
        AppSettings(daily_target=0)


def test_settings_reject_invalid_username():
    with pytest.raises(ValidationError):
        AppSettings(username="")
    with pytest.raises(ValidationError):
        AppSettings(username="bad user!")


def test_accepted_submission_derives_ist_date():
    ts = int(datetime(2026, 12, 24, 18, 45, 0, tzinfo=UTC).timestamp())
    sub = AcceptedSubmission(
        provider="leetcode_graphql",
        submission_id="12345",
        username="ViranshJ14",
        title="Two Sum",
        title_slug="two-sum",
        timestamp_utc=ts,
    )
    assert sub.ist_date == date(2026, 12, 25)
    assert sub.problem_url == "https://leetcode.com/problems/two-sum/"


def test_daily_record_defaults():
    rec = DailyRecord(ist_date=date(2026, 12, 24), target_count=1)
    assert rec.status == DailyStatus.PENDING
    assert rec.completed_count == 0
    assert rec.provider_status == ProviderStatus.UNKNOWN
