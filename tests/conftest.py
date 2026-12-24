"""Shared pytest fixtures for LeetCode Daily."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

IST = ZoneInfo("Asia/Kolkata")


@pytest.fixture
def ist_tz() -> ZoneInfo:
    return IST


@pytest.fixture
def tmp_db_path(tmp_path: Path) -> Path:
    return tmp_path / "leetcode_daily_test.db"


@pytest.fixture
def sample_utc_dt() -> datetime:
    # 2026-12-24 16:30:00 UTC == 2026-12-24 22:00:00 IST
    return datetime(2026, 12, 24, 16, 30, 0, tzinfo=UTC)
