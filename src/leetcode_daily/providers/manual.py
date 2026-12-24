"""Fallback importer for user-provided accepted-submission JSON evidence."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field

from leetcode_daily.core.models import AcceptedSubmission

MANUAL_PROVIDER_NAME = "manual_import"


class _ManualSubmissionEntry(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    title_slug: str = Field(min_length=1)
    status: str = Field(min_length=1)
    timestamp: int = Field(gt=0)


class _ManualEvidencePayload(BaseModel):
    username: str = Field(min_length=1)
    submissions: list[_ManualSubmissionEntry] = Field(default_factory=list)


def load_manual_evidence_file(
    file_path: Path,
    *,
    expected_username: str,
) -> list[AcceptedSubmission]:
    """Validate and import user-provided accepted-submission evidence from JSON.

    Only entries whose status equals 'Accepted' (case-insensitive) and whose
    username matches expected_username are returned.
    """
    raw = json.loads(Path(file_path).read_text(encoding="utf-8"))
    payload = _ManualEvidencePayload.model_validate(raw)

    if payload.username.strip().lower() != expected_username.strip().lower():
        raise ValueError(
            f"Evidence username '{payload.username}' does not match '{expected_username}'."
        )

    accepted: list[AcceptedSubmission] = []
    for entry in payload.submissions:
        if entry.status.strip().lower() != "accepted":
            continue
        accepted.append(
            AcceptedSubmission(
                provider=MANUAL_PROVIDER_NAME,
                submission_id=entry.id.strip(),
                username=payload.username.strip(),
                title=entry.title.strip(),
                title_slug=entry.title_slug.strip(),
                timestamp_utc=entry.timestamp,
                source="manual_import",
            )
        )
    return accepted
