"""Provider interface protocol."""

from __future__ import annotations

from typing import Protocol

from leetcode_daily.core.models import VerificationResult


class SubmissionProvider(Protocol):
    """Protocol implemented by submission verification providers."""

    name: str

    def fetch_recent_accepted(self, username: str, limit: int = 20) -> VerificationResult: ...
