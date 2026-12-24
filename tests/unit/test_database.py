"""Unit tests for SQLite persistence, schema migrations, deduplication, and transactions."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from leetcode_daily.core.models import (
    AcceptedSubmission,
    AppSettings,
    DailyStatus,
    ProviderHealth,
    ProviderStatus,
    WindowPosition,
)
from leetcode_daily.storage.database import LocalDatabase


def _sub(sub_id: str, title: str, slug: str, dt_utc: datetime, username: str = "ViranshJ14"):
    return AcceptedSubmission(
        provider="leetcode_graphql",
        submission_id=sub_id,
        username=username,
        title=title,
        title_slug=slug,
        timestamp_utc=int(dt_utc.timestamp()),
    )


def test_settings_persist_across_reopen(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    custom = AppSettings(username="ViranshJ14", reminder_time="21:30", daily_target=2, theme="dark")
    db.save_settings(custom)
    db.close()

    db2 = LocalDatabase(tmp_db_path)
    loaded = db2.load_settings()
    db2.close()
    assert loaded.reminder_time == "21:30"
    assert loaded.daily_target == 2
    assert loaded.username == "ViranshJ14"


def test_record_submission_deduplicates_and_updates_daily_atomically(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    ts = datetime(2026, 12, 24, 16, 0, 0, tzinfo=UTC)  # 21:30 IST
    s1 = _sub("1001", "Two Sum", "two-sum", ts)
    inserted_first = db.record_verified_submission(s1, target_count=1)
    inserted_second = db.record_verified_submission(s1, target_count=1)
    assert inserted_first is True
    assert inserted_second is False

    rec = db.get_daily_record(date(2026, 12, 24))
    assert rec is not None
    assert rec.completed_count == 1
    assert rec.status == DailyStatus.COMPLETED
    assert db.count_verified_submissions() == 1
    db.close()


def test_re_solving_same_problem_with_new_submission_id_counts(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    ts1 = datetime(2026, 12, 20, 10, 0, 0, tzinfo=UTC)
    ts2 = datetime(2026, 12, 24, 16, 45, 0, tzinfo=UTC)
    assert db.record_verified_submission(_sub("2001", "Two Sum", "two-sum", ts1), target_count=1)
    assert db.record_verified_submission(_sub("2002", "Two Sum", "two-sum", ts2), target_count=1)
    assert db.get_daily_record(date(2026, 12, 20)).status == DailyStatus.COMPLETED
    assert db.get_daily_record(date(2026, 12, 24)).status == DailyStatus.COMPLETED
    assert db.count_verified_submissions() == 2
    db.close()


def test_emergency_exit_event_does_not_mark_completion(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    db.record_emergency_exit(
        ist_date=date(2026, 12, 24),
        reason="user_confirmed",
        occurred_at_utc=datetime(2026, 12, 24, 17, 0, 0, tzinfo=UTC),
    )
    events = db.list_emergency_exits()
    assert len(events) == 1
    rec = db.get_daily_record(date(2026, 12, 24))
    assert rec is None or rec.status != DailyStatus.COMPLETED
    db.close()


def test_schema_migration_preserves_existing_v1_data(tmp_db_path: Path):
    # Simulate an older v1 database lacking newer columns/tables
    conn = sqlite3.connect(tmp_db_path)
    conn.execute("CREATE TABLE schema_version (version INTEGER PRIMARY KEY)")
    conn.execute("INSERT INTO schema_version (version) VALUES (1)")
    conn.execute(
        """
        CREATE TABLE settings (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    conn.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?)",
        ("app_settings", json.dumps({"username": "ViranshJ14", "reminder_time": "22:15"})),
    )
    conn.commit()
    conn.close()

    db = LocalDatabase(tmp_db_path)
    assert db.schema_version >= 2
    loaded = db.load_settings()
    assert loaded.reminder_time == "22:15"
    # New tables exist and work
    db.save_window_position(WindowPosition(x=100, y=200, screen_name="DISPLAY1"))
    pos = db.load_window_position()
    assert pos is not None and pos.x == 100 and pos.y == 200
    db.save_provider_health(
        ProviderHealth(provider="leetcode_graphql", status=ProviderStatus.OK, last_error=None)
    )
    health = db.load_provider_health("leetcode_graphql")
    assert health is not None and health.status == ProviderStatus.OK
    db.close()


def test_same_submission_id_across_manual_and_provider_deduplicated(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    ts = datetime(2026, 12, 24, 16, 0, 0, tzinfo=UTC)
    manual = AcceptedSubmission(
        provider="manual_import",
        submission_id="dup-123",
        username="ViranshJ14",
        title="Two Sum",
        title_slug="two-sum",
        timestamp_utc=int(ts.timestamp()),
        source="manual_import",
    )
    online = _sub("dup-123", "Two Sum", "two-sum", ts)
    assert db.record_verified_submission(manual, target_count=2) is True
    assert db.record_verified_submission(online, target_count=2) is False
    assert db.count_verified_submissions() == 1
    assert db.get_daily_record(date(2026, 12, 24)).completed_count == 1
    db.close()


def test_raising_target_clears_sticky_completed_status_for_unfinalized_day(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    ts1 = datetime(2026, 12, 24, 15, 0, 0, tzinfo=UTC)
    ts2 = datetime(2026, 12, 24, 15, 30, 0, tzinfo=UTC)
    assert db.record_verified_submission(_sub("t-1", "Two Sum", "two-sum", ts1), target_count=1)
    assert db.get_daily_record(date(2026, 12, 24)).status == DailyStatus.COMPLETED

    # Raise daily target to 3 and reconcile -> unfinalized day becomes pending (1/3)
    rec = db.reconcile_daily_target(
        ist_date=date(2026, 12, 24), target_count=3, username="ViranshJ14"
    )
    assert rec.completed_count == 1
    assert rec.target_count == 3
    assert rec.status == DailyStatus.PENDING

    # Recording a second submission under target=3 must NOT stick to completed (2/3)
    assert db.record_verified_submission(
        _sub("t-2", "Add Two Numbers", "add-two-numbers", ts2), target_count=3
    )
    rec2 = db.get_daily_record(date(2026, 12, 24))
    assert rec2.completed_count == 2
    assert rec2.target_count == 3
    assert rec2.status == DailyStatus.PENDING
    db.close()


def test_manual_import_counted_separately_and_upgraded_by_provider_verified(tmp_db_path: Path):
    db = LocalDatabase(tmp_db_path)
    ts = datetime(2026, 12, 24, 16, 0, 0, tzinfo=UTC)
    manual = AcceptedSubmission(
        provider="manual_import",
        submission_id="upg-1",
        username="ViranshJ14",
        title="Two Sum",
        title_slug="two-sum",
        timestamp_utc=int(ts.timestamp()),
        source="manual_import",
    )
    assert db.record_verified_submission(manual, target_count=1) is True
    assert db.count_verified_submissions(username="ViranshJ14") == 0
    assert db.count_manual_submissions(username="ViranshJ14") == 1

    # Later confirmed by LeetCode GraphQL -> upgraded in place without double-counting
    online = _sub("upg-1", "Two Sum", "two-sum", ts)
    assert db.record_verified_submission(online, target_count=1) is False
    assert db.count_verified_submissions(username="ViranshJ14") == 1
    assert db.count_manual_submissions(username="ViranshJ14") == 0
    recent = db.list_recent_submissions(limit=5, username="ViranshJ14")
    assert len(recent) == 1
    assert recent[0].source == "provider_verified"
    db.close()


def test_late_accepted_submission_promotes_finalized_unavailable_day_to_completed(
    tmp_db_path: Path,
):
    from leetcode_daily.core.models import DailyRecord

    db = LocalDatabase(tmp_db_path)
    day = date(2026, 12, 23)
    db.upsert_daily_record(
        DailyRecord(
            ist_date=day,
            target_count=1,
            completed_count=0,
            status=DailyStatus.UNAVAILABLE,
            provider_status=ProviderStatus.UNAVAILABLE,
            finalized=True,
        )
    )
    assert db.get_daily_record(day).status == DailyStatus.UNAVAILABLE

    ts = datetime(2026, 12, 23, 17, 0, 0, tzinfo=UTC)  # 22:30 IST Dec 23
    assert db.record_verified_submission(_sub("late-1", "Two Sum", "two-sum", ts), target_count=1)
    updated = db.get_daily_record(day)
    assert updated.completed_count == 1
    assert updated.status == DailyStatus.COMPLETED
    db.close()
