"""Integration tests for CSV and JSON exports."""

from __future__ import annotations

import csv
import json
from datetime import UTC, datetime
from pathlib import Path

from leetcode_daily.core.models import AcceptedSubmission
from leetcode_daily.storage.database import LocalDatabase


def test_exports_csv_and_json(tmp_db_path: Path, tmp_path: Path):
    db = LocalDatabase(tmp_db_path)
    sub = AcceptedSubmission(
        provider="leetcode_graphql",
        submission_id="555",
        username="ViranshJ14",
        title="Binary Search",
        title_slug="binary-search",
        timestamp_utc=int(datetime(2026, 12, 24, 15, 0, 0, tzinfo=UTC).timestamp()),
    )
    db.record_verified_submission(sub, target_count=1)

    csv_path = db.export_csv(tmp_path / "out.csv")
    json_path = db.export_json(tmp_path / "out.json")
    db.close()

    with csv_path.open(encoding="utf-8") as f:
        rows = list(csv.reader(f))
    assert rows[0][0] == "ist_date"
    assert rows[1][4] == "555"
    assert rows[1][5] == "Binary Search"

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] >= 2
    assert len(payload["verified_submissions"]) == 1
    assert payload["verified_submissions"][0]["submission_id"] == "555"
