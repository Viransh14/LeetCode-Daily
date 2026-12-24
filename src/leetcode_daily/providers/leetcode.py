"""Public LeetCode GraphQL accepted-submission provider.

Verified live on 2026-12-24 without authentication or cookies:
POST https://leetcode.com/graphql/
Query: matchedUser + recentAcSubmissionList (accepted-only contract).
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import UTC, date, datetime
from email.utils import parsedate_to_datetime

import httpx
from pydantic import BaseModel, Field, ValidationError

from leetcode_daily.config import APP_VERSION, LEETCODE_GRAPHQL_URL
from leetcode_daily.core.models import (
    AcceptedSubmission,
    ProviderStatus,
    VerificationResult,
)

logger = logging.getLogger(__name__)

PROVIDER_NAME = "leetcode_graphql"

_RECENT_AC_QUERY = """
query recentAcSubmissions($username: String!, $limit: Int!) {
  matchedUser(username: $username) {
    username
  }
  recentAcSubmissionList(username: $username, limit: $limit) {
    id
    title
    titleSlug
    timestamp
  }
}
""".strip()


class _MatchedUser(BaseModel):
    username: str = Field(min_length=1)


class _RawAcSubmission(BaseModel):
    id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    titleSlug: str = Field(min_length=1)
    timestamp: str | int


class _GraphQLData(BaseModel):
    matchedUser: _MatchedUser | None = None
    recentAcSubmissionList: list[_RawAcSubmission] | None = None


class _GraphQLResponse(BaseModel):
    data: _GraphQLData | None = None
    errors: list[dict] | None = None


@dataclass(slots=True)
class BackoffPolicy:
    """Bounded exponential backoff policy respecting HTTP Retry-After."""

    base_seconds: int = 30
    max_seconds: int = 600

    def next_delay_seconds(
        self,
        consecutive_failures: int,
        *,
        retry_after_seconds: int | None = None,
    ) -> int:
        failures = max(1, consecutive_failures)
        computed = min(self.max_seconds, self.base_seconds * (2 ** (failures - 1)))
        if retry_after_seconds is not None and retry_after_seconds > 0:
            return max(retry_after_seconds, computed)
        return computed


def filter_qualifying_submissions(
    submissions: list[AcceptedSubmission],
    *,
    username: str,
    ist_date: date,
) -> list[AcceptedSubmission]:
    """Return submissions belonging to username whose IST calendar date matches ist_date."""
    target_user = username.strip().lower()
    seen: set[tuple[str, str]] = set()
    qualifying: list[AcceptedSubmission] = []
    for sub in submissions:
        if sub.username.strip().lower() != target_user:
            continue
        if sub.ist_date != ist_date:
            continue
        key = (sub.provider, sub.submission_id)
        if key in seen:
            continue
        seen.add(key)
        qualifying.append(sub)
    return qualifying


def _parse_retry_after(header_val: str | None, *, now_utc: datetime | None = None) -> int | None:
    if not header_val:
        return None
    stripped = header_val.strip()
    if stripped.isdigit():
        return int(stripped)
    try:
        target = parsedate_to_datetime(stripped)
        if target.tzinfo is None:
            target = target.replace(tzinfo=UTC)
        ref = now_utc or datetime.now(UTC)
        delta = (target - ref).total_seconds()
        return max(0, int(math.ceil(delta)))
    except (TypeError, ValueError, OverflowError):
        return None


class LeetCodeGraphQLProvider:
    """Queries LeetCode's public recentAcSubmissionList GraphQL field over HTTPS."""

    name = PROVIDER_NAME

    def __init__(
        self,
        *,
        endpoint: str = LEETCODE_GRAPHQL_URL,
        timeout_seconds: float = 12.0,
        client: httpx.Client | None = None,
    ) -> None:
        self._endpoint = endpoint
        self._timeout = timeout_seconds
        self._client = client

    def fetch_recent_accepted(self, username: str, limit: int = 20) -> VerificationResult:
        checked_at = datetime.now(UTC)
        clean_user = username.strip()
        headers = {
            "User-Agent": f"LeetCodeDaily/{APP_VERSION} (+https://leetcode.com/problemset/)",
            "Referer": f"https://leetcode.com/u/{clean_user}/",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        body = {
            "query": _RECENT_AC_QUERY,
            "variables": {"username": clean_user, "limit": max(1, min(limit, 50))},
        }

        try:
            if self._client is not None:
                resp = self._client.post(
                    self._endpoint, json=body, headers=headers, timeout=self._timeout
                )
            else:
                with httpx.Client(verify=True, follow_redirects=False) as client:
                    resp = client.post(
                        self._endpoint, json=body, headers=headers, timeout=self._timeout
                    )
        except (httpx.ConnectError, httpx.NetworkError, httpx.TimeoutException) as exc:
            logger.warning("LeetCode network failure: %s", type(exc).__name__)
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.OFFLINE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=f"Network error: {type(exc).__name__}",
            )
        except httpx.HTTPError as exc:
            logger.warning("LeetCode HTTP error: %s", type(exc).__name__)
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=f"HTTP error: {type(exc).__name__}",
            )

        if resp.status_code == 429:
            retry_after = _parse_retry_after(
                resp.headers.get("Retry-After"), now_utc=checked_at
            )
            logger.warning("LeetCode rate limited (HTTP 429, Retry-After=%s)", retry_after)
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.RATE_LIMITED,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Rate limited by LeetCode (HTTP 429).",
                retry_after_seconds=retry_after,
            )

        if resp.status_code == 403:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Access restricted by provider (HTTP 403).",
            )

        if resp.status_code >= 500:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=f"LeetCode service unavailable (HTTP {resp.status_code}).",
            )

        if resp.status_code != 200:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=f"Unexpected HTTP status {resp.status_code}.",
            )

        try:
            raw_json = resp.json()
        except ValueError:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider returned non-JSON response.",
            )

        try:
            parsed = _GraphQLResponse.model_validate(raw_json)
        except ValidationError:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider response did not match expected schema.",
            )

        if parsed.errors:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider returned GraphQL errors.",
            )

        if parsed.data is None:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider response missing data field.",
            )

        if parsed.data.matchedUser is None:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.USER_NOT_FOUND,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=f"LeetCode user '{clean_user}' was not found.",
            )

        returned_user = parsed.data.matchedUser.username
        if returned_user.strip().lower() != clean_user.lower():
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider returned mismatched username.",
            )

        raw_list = parsed.data.recentAcSubmissionList
        if raw_list is None:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message="Provider response missing recentAcSubmissionList.",
            )

        submissions: list[AcceptedSubmission] = []
        invalid_count = 0
        for item in raw_list:
            try:
                ts_int = int(item.timestamp)
                if ts_int <= 0:
                    invalid_count += 1
                    continue
                submissions.append(
                    AcceptedSubmission(
                        provider=self.name,
                        submission_id=str(item.id).strip(),
                        username=returned_user,
                        title=item.title.strip(),
                        title_slug=item.titleSlug.strip(),
                        timestamp_utc=ts_int,
                        source="provider_verified",
                    )
                )
            except (ValueError, ValidationError):
                invalid_count += 1
                logger.warning("Skipping invalid submission entry from provider.")
                continue

        if invalid_count > 0:
            return VerificationResult(
                provider=self.name,
                status=ProviderStatus.SCHEMA_ERROR,
                checked_at_utc=checked_at,
                username=clean_user,
                error_message=(
                    f"Provider returned {invalid_count} unparseable submission entry(ies)."
                ),
            )

        return VerificationResult(
            provider=self.name,
            status=ProviderStatus.OK,
            checked_at_utc=checked_at,
            username=returned_user,
            submissions=submissions,
        )
