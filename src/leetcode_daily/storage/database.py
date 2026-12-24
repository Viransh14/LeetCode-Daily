"""Local SQLite persistence with schema versioning, migrations, and exports."""

from __future__ import annotations

import csv
import json
import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

from leetcode_daily.core.models import (
    AcceptedSubmission,
    AppSettings,
    DailyRecord,
    DailyStatus,
    EmergencyExitEvent,
    ProviderHealth,
    ProviderStatus,
    ReminderEvent,
    WindowPosition,
)

CURRENT_SCHEMA_VERSION = 2


class LocalDatabase:
    """Thread-safe-configured single-process SQLite store for LeetCode Daily."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), timeout=10.0)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.execute("PRAGMA busy_timeout=5000")
        self._migrate()

    @property
    def schema_version(self) -> int:
        row = self._conn.execute("SELECT MAX(version) AS v FROM schema_version").fetchone()
        return int(row["v"]) if row and row["v"] is not None else 0

    def close(self) -> None:
        self._conn.close()

    def _migrate(self) -> None:
        with self._conn:
            self._conn.execute(
                "CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY)"
            )
            current = self.schema_version

            if current < 1:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version) VALUES (1)"
                )

            if current < 2:
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS settings (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS verified_submissions (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        provider TEXT NOT NULL,
                        submission_id TEXT NOT NULL,
                        username TEXT NOT NULL,
                        title TEXT NOT NULL,
                        title_slug TEXT NOT NULL,
                        timestamp_utc INTEGER NOT NULL,
                        ist_date TEXT NOT NULL,
                        source TEXT NOT NULL DEFAULT 'provider_verified',
                        imported_at_utc TEXT NOT NULL,
                        UNIQUE(provider, submission_id)
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS daily_records (
                        ist_date TEXT PRIMARY KEY,
                        target_count INTEGER NOT NULL DEFAULT 1,
                        completed_count INTEGER NOT NULL DEFAULT 0,
                        status TEXT NOT NULL DEFAULT 'pending',
                        provider_status TEXT NOT NULL DEFAULT 'unknown',
                        last_verified_at_utc TEXT,
                        finalized INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS reminder_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ist_date TEXT NOT NULL,
                        event_type TEXT NOT NULL,
                        detail TEXT NOT NULL DEFAULT '',
                        occurred_at_utc TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS emergency_exit_events (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        ist_date TEXT NOT NULL,
                        reason TEXT NOT NULL DEFAULT 'user_confirmed',
                        occurred_at_utc TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS provider_health (
                        provider TEXT PRIMARY KEY,
                        status TEXT NOT NULL,
                        last_check_at_utc TEXT,
                        last_success_at_utc TEXT,
                        last_error TEXT,
                        consecutive_failures INTEGER NOT NULL DEFAULT 0,
                        backoff_until_utc TEXT,
                        rate_limit_retry_after_seconds INTEGER
                    )
                    """
                )
                self._conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS app_state (
                        key TEXT PRIMARY KEY,
                        value TEXT NOT NULL
                    )
                    """
                )
                self._conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_submissions_ist_date "
                    "ON verified_submissions (ist_date)"
                )
                self._conn.execute(
                    "INSERT OR IGNORE INTO schema_version (version) VALUES (?)",
                    (CURRENT_SCHEMA_VERSION,),
                )

    # --- Settings ---

    def save_settings(self, settings: AppSettings) -> None:
        payload = settings.model_dump_json()
        with self._conn:
            self._conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                ("app_settings", payload),
            )

    def load_settings(self) -> AppSettings:
        row = self._conn.execute(
            "SELECT value FROM settings WHERE key = ?", ("app_settings",)
        ).fetchone()
        if not row:
            return AppSettings()
        data = json.loads(row["value"])
        return AppSettings.model_validate(data)

    # --- Window position & app state ---

    def save_window_position(self, pos: WindowPosition) -> None:
        self.set_state("window_position", pos.model_dump_json())

    def load_window_position(self) -> WindowPosition | None:
        raw = self.get_state("window_position")
        if not raw:
            return None
        return WindowPosition.model_validate_json(raw)

    def set_state(self, key: str, value: str) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO app_state (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (key, value),
            )

    def get_state(self, key: str) -> str | None:
        row = self._conn.execute("SELECT value FROM app_state WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    @staticmethod
    def completion_ack_key(username: str, ist_date: date, target_count: int) -> str:
        return f"completion_ack:{username.strip().lower()}:{ist_date.isoformat()}:{target_count}"

    def is_completion_acknowledged(
        self, username: str, ist_date: date, target_count: int
    ) -> bool:
        """Return True if the one-time completion event for (user, date, target) was sent."""
        key = self.completion_ack_key(username, ist_date, target_count)
        return self.get_state(key) is not None

    def acknowledge_completion(
        self,
        username: str,
        ist_date: date,
        target_count: int,
        *,
        occurred_at_utc: datetime | None = None,
    ) -> None:
        """Persist idempotent acknowledgement of a completion notification in SQLite."""
        key = self.completion_ack_key(username, ist_date, target_count)
        ts = (occurred_at_utc or datetime.now(UTC)).astimezone(UTC).isoformat()
        self.set_state(key, ts)

    # --- Submissions & daily records ---

    def record_verified_submission(
        self,
        submission: AcceptedSubmission,
        *,
        target_count: int = 1,
    ) -> bool:
        """Insert a unique verified submission and atomically update the IST daily record.

        Returns True if newly inserted, False if duplicate.
        """
        ist_day_str = submission.ist_date.isoformat()
        with self._conn:
            # Avoid double-counting the same LeetCode submission ID across manual/provider sources.
            # If a manual import is later confirmed by LeetCode, upgrade its provenance in place.
            existing_same_id = self._conn.execute(
                """
                SELECT id, source, ist_date FROM verified_submissions
                WHERE LOWER(username) = LOWER(?) AND submission_id = ?
                LIMIT 1
                """,
                (submission.username, submission.submission_id),
            ).fetchone()
            if existing_same_id is not None:
                if (
                    existing_same_id["source"] == "manual_import"
                    and submission.source == "provider_verified"
                ):
                    old_day_str = str(existing_same_id["ist_date"])
                    self._conn.execute(
                        """
                        UPDATE verified_submissions
                        SET provider = ?, source = ?, title = ?, title_slug = ?,
                            timestamp_utc = ?, ist_date = ?
                        WHERE id = ?
                        """,
                        (
                            submission.provider,
                            submission.source,
                            submission.title,
                            submission.title_slug,
                            submission.timestamp_utc,
                            ist_day_str,
                            int(existing_same_id["id"]),
                        ),
                    )
                    if old_day_str != ist_day_str:
                        self._recount_day_in_tx(
                            old_day_str, submission.username, target_count
                        )
                        self._recount_day_in_tx(
                            ist_day_str, submission.username, target_count
                        )
                return False

            cursor = self._conn.execute(
                """
                INSERT OR IGNORE INTO verified_submissions (
                    provider, submission_id, username, title, title_slug,
                    timestamp_utc, ist_date, source, imported_at_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    submission.provider,
                    submission.submission_id,
                    submission.username,
                    submission.title,
                    submission.title_slug,
                    submission.timestamp_utc,
                    ist_day_str,
                    submission.source,
                    submission.imported_at_utc.astimezone(UTC).isoformat(),
                ),
            )
            inserted = cursor.rowcount > 0

            if inserted:
                count_row = self._conn.execute(
                    "SELECT COUNT(*) AS c FROM verified_submissions "
                    "WHERE ist_date = ? AND LOWER(username) = LOWER(?)",
                    (ist_day_str, submission.username),
                ).fetchone()
                total_for_day = int(count_row["c"]) if count_row else 1
                new_status = (
                    DailyStatus.COMPLETED.value
                    if total_for_day >= target_count
                    else DailyStatus.PENDING.value
                )
                now_iso = datetime.now(UTC).isoformat()
                self._conn.execute(
                    """
                    INSERT INTO daily_records (
                        ist_date, target_count, completed_count, status,
                        provider_status, last_verified_at_utc, finalized
                    ) VALUES (?, ?, ?, ?, ?, ?, 0)
                    ON CONFLICT(ist_date) DO UPDATE SET
                        target_count = excluded.target_count,
                        completed_count = excluded.completed_count,
                        status = CASE
                            WHEN excluded.completed_count >= excluded.target_count
                            THEN 'completed'
                            WHEN daily_records.finalized = 1 THEN daily_records.status
                            ELSE 'pending'
                        END,
                        provider_status = 'ok',
                        last_verified_at_utc = excluded.last_verified_at_utc
                    """,
                    (
                        ist_day_str,
                        target_count,
                        total_for_day,
                        new_status,
                        ProviderStatus.OK.value,
                        now_iso,
                    ),
                )
        return inserted

    def reconcile_daily_target(
        self,
        *,
        ist_date: date,
        target_count: int,
        username: str,
    ) -> DailyRecord:
        """Recompute an unfinalized day's status against an updated daily target and user."""
        ist_day_str = ist_date.isoformat()
        with self._conn:
            count_row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM verified_submissions "
                "WHERE ist_date = ? AND LOWER(username) = LOWER(?)",
                (ist_day_str, username.strip()),
            ).fetchone()
            total_for_day = int(count_row["c"]) if count_row else 0
            existing = self._conn.execute(
                "SELECT provider_status, last_verified_at_utc, finalized "
                "FROM daily_records WHERE ist_date = ?",
                (ist_day_str,),
            ).fetchone()
            finalized = int(existing["finalized"]) if existing else 0
            prov = str(existing["provider_status"]) if existing else ProviderStatus.UNKNOWN.value
            last_ver = existing["last_verified_at_utc"] if existing else None
            new_status = (
                DailyStatus.COMPLETED.value
                if total_for_day >= target_count
                else DailyStatus.PENDING.value
            )
            if existing is not None and finalized == 1:
                row = self._conn.execute(
                    "SELECT * FROM daily_records WHERE ist_date = ?", (ist_day_str,)
                ).fetchone()
                return self._row_to_daily(row)

            self._conn.execute(
                """
                INSERT INTO daily_records (
                    ist_date, target_count, completed_count, status,
                    provider_status, last_verified_at_utc, finalized
                ) VALUES (?, ?, ?, ?, ?, ?, 0)
                ON CONFLICT(ist_date) DO UPDATE SET
                    target_count = excluded.target_count,
                    completed_count = excluded.completed_count,
                    status = excluded.status
                """,
                (ist_day_str, target_count, total_for_day, new_status, prov, last_ver),
            )
            row = self._conn.execute(
                "SELECT * FROM daily_records WHERE ist_date = ?", (ist_day_str,)
            ).fetchone()
            return self._row_to_daily(row)

    def upsert_daily_record(self, record: DailyRecord) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO daily_records (
                    ist_date, target_count, completed_count, status,
                    provider_status, last_verified_at_utc, finalized
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(ist_date) DO UPDATE SET
                    target_count = excluded.target_count,
                    completed_count = CASE
                        WHEN daily_records.finalized = 1
                        THEN MAX(daily_records.completed_count, excluded.completed_count)
                        ELSE excluded.completed_count
                    END,
                    status = CASE
                        WHEN excluded.completed_count >= excluded.target_count THEN 'completed'
                        WHEN daily_records.finalized = 1 THEN daily_records.status
                        ELSE excluded.status
                    END,
                    provider_status = excluded.provider_status,
                    last_verified_at_utc = COALESCE(
                        excluded.last_verified_at_utc, daily_records.last_verified_at_utc
                    ),
                    finalized = MAX(daily_records.finalized, excluded.finalized)
                """,
                (
                    record.ist_date.isoformat(),
                    record.target_count,
                    record.completed_count,
                    record.status.value,
                    record.provider_status.value,
                    (
                        record.last_verified_at_utc.astimezone(UTC).isoformat()
                        if record.last_verified_at_utc
                        else None
                    ),
                    1 if record.finalized else 0,
                ),
            )

    def _recount_day_in_tx(self, ist_day_str: str, username: str, target_count: int) -> None:
        count_row = self._conn.execute(
            "SELECT COUNT(*) AS c FROM verified_submissions "
            "WHERE ist_date = ? AND LOWER(username) = LOWER(?)",
            (ist_day_str, username.strip()),
        ).fetchone()
        total_for_day = int(count_row["c"]) if count_row else 0
        now_iso = datetime.now(UTC).isoformat()
        new_status = (
            DailyStatus.COMPLETED.value
            if total_for_day >= target_count
            else DailyStatus.PENDING.value
        )
        self._conn.execute(
            """
            INSERT INTO daily_records (
                ist_date, target_count, completed_count, status,
                provider_status, last_verified_at_utc, finalized
            ) VALUES (?, ?, ?, ?, 'ok', ?, 0)
            ON CONFLICT(ist_date) DO UPDATE SET
                target_count = excluded.target_count,
                completed_count = excluded.completed_count,
                status = CASE
                    WHEN excluded.completed_count >= excluded.target_count THEN 'completed'
                    WHEN daily_records.finalized = 1 THEN daily_records.status
                    ELSE 'pending'
                END,
                provider_status = 'ok',
                last_verified_at_utc = excluded.last_verified_at_utc
            """,
            (ist_day_str, target_count, total_for_day, new_status, now_iso),
        )

    def get_daily_record(self, ist_date: date) -> DailyRecord | None:
        row = self._conn.execute(
            "SELECT * FROM daily_records WHERE ist_date = ?", (ist_date.isoformat(),)
        ).fetchone()
        return self._row_to_daily(row) if row else None

    def list_daily_records(self, *, limit: int | None = 365) -> list[DailyRecord]:
        if limit is None:
            rows = self._conn.execute(
                "SELECT * FROM daily_records ORDER BY ist_date DESC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM daily_records ORDER BY ist_date DESC LIMIT ?", (limit,)
            ).fetchall()
        return [self._row_to_daily(r) for r in rows]

    def get_completed_counts_map(self, *, username: str | None = None) -> dict[date, int]:
        if username:
            rows = self._conn.execute(
                "SELECT ist_date, COUNT(*) AS c FROM verified_submissions "
                "WHERE LOWER(username) = LOWER(?) GROUP BY ist_date",
                (username.strip(),),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT ist_date, COUNT(*) AS c FROM verified_submissions GROUP BY ist_date"
            ).fetchall()
        return {date.fromisoformat(r["ist_date"]): int(r["c"]) for r in rows}

    def get_successful_check_days(self) -> set[date]:
        rows = self._conn.execute(
            "SELECT ist_date FROM daily_records WHERE provider_status = 'ok'"
        ).fetchall()
        return {date.fromisoformat(r["ist_date"]) for r in rows}

    def list_recent_submissions(
        self, *, limit: int | None = 25, username: str | None = None
    ) -> list[AcceptedSubmission]:
        if username and limit is None:
            rows = self._conn.execute(
                "SELECT * FROM verified_submissions WHERE LOWER(username) = LOWER(?) "
                "ORDER BY timestamp_utc DESC",
                (username.strip(),),
            ).fetchall()
        elif username:
            rows = self._conn.execute(
                "SELECT * FROM verified_submissions WHERE LOWER(username) = LOWER(?) "
                "ORDER BY timestamp_utc DESC LIMIT ?",
                (username.strip(), limit),
            ).fetchall()
        elif limit is None:
            rows = self._conn.execute(
                "SELECT * FROM verified_submissions ORDER BY timestamp_utc DESC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM verified_submissions ORDER BY timestamp_utc DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._row_to_submission(r) for r in rows]

    def count_verified_submissions(self, *, username: str | None = None) -> int:
        """Count submissions independently verified by a LeetCode provider."""
        if username:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM verified_submissions "
                "WHERE LOWER(username) = LOWER(?) AND source = 'provider_verified'",
                (username.strip(),),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM verified_submissions "
                "WHERE source = 'provider_verified'"
            ).fetchone()
        return int(row["c"]) if row else 0

    def count_manual_submissions(self, *, username: str | None = None) -> int:
        """Count user-imported submissions that are not independently verified."""
        if username:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM verified_submissions "
                "WHERE LOWER(username) = LOWER(?) AND source = 'manual_import'",
                (username.strip(),),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT COUNT(*) AS c FROM verified_submissions "
                "WHERE source = 'manual_import'"
            ).fetchone()
        return int(row["c"]) if row else 0

    # --- Events ---

    def record_reminder_event(
        self,
        *,
        ist_date: date,
        event_type: str,
        detail: str = "",
        occurred_at_utc: datetime | None = None,
    ) -> None:
        ts = (occurred_at_utc or datetime.now(UTC)).astimezone(UTC).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO reminder_events (ist_date, event_type, detail, occurred_at_utc)
                VALUES (?, ?, ?, ?)
                """,
                (ist_date.isoformat(), event_type, detail, ts),
            )

    def list_reminder_events(self, *, limit: int = 100) -> list[ReminderEvent]:
        rows = self._conn.execute(
            "SELECT * FROM reminder_events ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            ReminderEvent(
                id=int(r["id"]),
                ist_date=date.fromisoformat(r["ist_date"]),
                event_type=str(r["event_type"]),
                detail=str(r["detail"]),
                occurred_at_utc=datetime.fromisoformat(r["occurred_at_utc"]),
            )
            for r in rows
        ]

    def record_emergency_exit(
        self,
        *,
        ist_date: date,
        reason: str = "user_confirmed",
        occurred_at_utc: datetime | None = None,
    ) -> None:
        ts = (occurred_at_utc or datetime.now(UTC)).astimezone(UTC).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO emergency_exit_events (ist_date, reason, occurred_at_utc)
                VALUES (?, ?, ?)
                """,
                (ist_date.isoformat(), reason, ts),
            )
            self._conn.execute(
                """
                INSERT INTO reminder_events (ist_date, event_type, detail, occurred_at_utc)
                VALUES (?, ?, ?, ?)
                """,
                (ist_date.isoformat(), "emergency_exit", reason, ts),
            )

    def list_emergency_exits(self, *, limit: int | None = 100) -> list[EmergencyExitEvent]:
        if limit is None:
            rows = self._conn.execute(
                "SELECT * FROM emergency_exit_events ORDER BY id DESC"
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM emergency_exit_events ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [
            EmergencyExitEvent(
                id=int(r["id"]),
                ist_date=date.fromisoformat(r["ist_date"]),
                reason=str(r["reason"]),
                occurred_at_utc=datetime.fromisoformat(r["occurred_at_utc"]),
            )
            for r in rows
        ]

    # --- Provider health ---

    def save_provider_health(self, health: ProviderHealth) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO provider_health (
                    provider, status, last_check_at_utc, last_success_at_utc,
                    last_error, consecutive_failures, backoff_until_utc,
                    rate_limit_retry_after_seconds
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(provider) DO UPDATE SET
                    status = excluded.status,
                    last_check_at_utc = excluded.last_check_at_utc,
                    last_success_at_utc = COALESCE(
                        excluded.last_success_at_utc, provider_health.last_success_at_utc
                    ),
                    last_error = excluded.last_error,
                    consecutive_failures = excluded.consecutive_failures,
                    backoff_until_utc = excluded.backoff_until_utc,
                    rate_limit_retry_after_seconds = excluded.rate_limit_retry_after_seconds
                """,
                (
                    health.provider,
                    health.status.value,
                    _opt_iso(health.last_check_at_utc),
                    _opt_iso(health.last_success_at_utc),
                    health.last_error,
                    health.consecutive_failures,
                    _opt_iso(health.backoff_until_utc),
                    health.rate_limit_retry_after_seconds,
                ),
            )

    def load_provider_health(self, provider: str) -> ProviderHealth | None:
        row = self._conn.execute(
            "SELECT * FROM provider_health WHERE provider = ?", (provider,)
        ).fetchone()
        if not row:
            return None
        return ProviderHealth(
            provider=str(row["provider"]),
            status=ProviderStatus(row["status"]),
            last_check_at_utc=_opt_dt(row["last_check_at_utc"]),
            last_success_at_utc=_opt_dt(row["last_success_at_utc"]),
            last_error=row["last_error"],
            consecutive_failures=int(row["consecutive_failures"]),
            backoff_until_utc=_opt_dt(row["backoff_until_utc"]),
            rate_limit_retry_after_seconds=row["rate_limit_retry_after_seconds"],
        )

    # --- Exports ---

    def export_json(self, output_path: Path) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "exported_at_utc": datetime.now(UTC).isoformat(),
            "schema_version": self.schema_version,
            "settings": self.load_settings().model_dump(mode="json"),
            "daily_records": [
                r.model_dump(mode="json") for r in self.list_daily_records(limit=None)
            ],
            "verified_submissions": [
                s.model_dump(mode="json") for s in self.list_recent_submissions(limit=None)
            ],
            "emergency_exits": [
                e.model_dump(mode="json") for e in self.list_emergency_exits(limit=None)
            ],
        }
        output_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        return output_path

    def export_csv(self, output_path: Path) -> Path:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        subs = self.list_recent_submissions(limit=None)
        with output_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(
                [
                    "ist_date",
                    "timestamp_utc",
                    "username",
                    "provider",
                    "submission_id",
                    "title",
                    "title_slug",
                    "source",
                    "problem_url",
                ]
            )
            for s in subs:
                writer.writerow(
                    [
                        s.ist_date.isoformat(),
                        s.timestamp_utc,
                        s.username,
                        s.provider,
                        s.submission_id,
                        s.title,
                        s.title_slug,
                        s.source,
                        s.problem_url,
                    ]
                )
        return output_path

    @staticmethod
    def _row_to_daily(row: sqlite3.Row) -> DailyRecord:
        return DailyRecord(
            ist_date=date.fromisoformat(row["ist_date"]),
            target_count=int(row["target_count"]),
            completed_count=int(row["completed_count"]),
            status=DailyStatus(row["status"]),
            provider_status=ProviderStatus(row["provider_status"]),
            last_verified_at_utc=_opt_dt(row["last_verified_at_utc"]),
            finalized=bool(row["finalized"]),
        )

    @staticmethod
    def _row_to_submission(row: sqlite3.Row) -> AcceptedSubmission:
        return AcceptedSubmission(
            provider=str(row["provider"]),
            submission_id=str(row["submission_id"]),
            username=str(row["username"]),
            title=str(row["title"]),
            title_slug=str(row["title_slug"]),
            timestamp_utc=int(row["timestamp_utc"]),
            source=str(row["source"]),
            imported_at_utc=datetime.fromisoformat(row["imported_at_utc"]),
        )


def _opt_iso(dt: datetime | None) -> str | None:
    return dt.astimezone(UTC).isoformat() if dt else None


def _opt_dt(raw: str | None) -> datetime | None:
    return datetime.fromisoformat(raw) if raw else None
