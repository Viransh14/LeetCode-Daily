"""Unit tests for LeetCodeGraphQLProvider and manual evidence import."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
import respx

from leetcode_daily.config import LEETCODE_GRAPHQL_URL
from leetcode_daily.core.models import ProviderStatus
from leetcode_daily.providers.leetcode import (
    BackoffPolicy,
    LeetCodeGraphQLProvider,
    filter_qualifying_submissions,
)
from leetcode_daily.providers.manual import load_manual_evidence_file


def _ok_payload(username: str = "ViranshJ14", subs: list[dict] | None = None) -> dict:
    return {
        "data": {
            "matchedUser": {"username": username},
            "recentAcSubmissionList": subs
            if subs is not None
            else [
                {
                    "id": "2223763576",
                    "title": "Add Two Numbers",
                    "titleSlug": "add-two-numbers",
                    "timestamp": str(
                        int(datetime(2026, 12, 24, 16, 45, 0, tzinfo=UTC).timestamp())
                    ),
                }
            ],
        }
    }


@respx.mock
def test_provider_parses_valid_accepted_submissions():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, json=_ok_payload())
    )
    provider = LeetCodeGraphQLProvider()
    res = provider.fetch_recent_accepted("ViranshJ14", limit=10)
    assert res.status == ProviderStatus.OK
    assert len(res.submissions) == 1
    assert res.submissions[0].submission_id == "2223763576"
    assert res.submissions[0].title == "Add Two Numbers"
    assert res.submissions[0].username == "ViranshJ14"


@respx.mock
def test_provider_handles_user_not_found():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(
            200, json={"data": {"matchedUser": None, "recentAcSubmissionList": []}}
        )
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("NoSuchUser999")
    assert res.status == ProviderStatus.USER_NOT_FOUND
    assert res.submissions == []


@respx.mock
def test_provider_handles_rate_limit_retry_after():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(429, headers={"Retry-After": "120"}, text="Too Many Requests")
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.RATE_LIMITED
    assert res.retry_after_seconds == 120


@respx.mock
def test_provider_handles_network_error_as_offline():
    respx.post(LEETCODE_GRAPHQL_URL).mock(side_effect=httpx.ConnectError("Network unreachable"))
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.OFFLINE
    assert res.submissions == []


@respx.mock
def test_provider_handles_malformed_json_and_schema_error():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, text="<html>challenge</html>")
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.SCHEMA_ERROR
    assert res.submissions == []


@respx.mock
def test_provider_handles_graphql_errors_payload():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, json={"errors": [{"message": "Rate limited"}]})
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.UNAVAILABLE


@respx.mock
def test_provider_rejects_mismatched_username():
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(200, json=_ok_payload(username="SomeoneElse"))
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.SCHEMA_ERROR
    assert res.submissions == []


def test_filter_qualifying_rejects_old_and_wrong_user():
    today_ts = int(datetime(2026, 12, 24, 16, 45, 0, tzinfo=UTC).timestamp())
    yesterday_ts = int(datetime(2026, 12, 23, 18, 0, 0, tzinfo=UTC).timestamp())  # 23:30 IST Dec 23
    from leetcode_daily.core.models import AcceptedSubmission

    subs = [
        AcceptedSubmission(
            provider="leetcode_graphql",
            submission_id="1",
            username="ViranshJ14",
            title="Today Problem",
            title_slug="today-problem",
            timestamp_utc=today_ts,
        ),
        AcceptedSubmission(
            provider="leetcode_graphql",
            submission_id="2",
            username="ViranshJ14",
            title="Old Problem",
            title_slug="old-problem",
            timestamp_utc=yesterday_ts,
        ),
        AcceptedSubmission(
            provider="leetcode_graphql",
            submission_id="3",
            username="OtherUser",
            title="Wrong User",
            title_slug="wrong-user",
            timestamp_utc=today_ts,
        ),
    ]
    from datetime import date

    qualifying = filter_qualifying_submissions(
        subs, username="ViranshJ14", ist_date=date(2026, 12, 24)
    )
    assert [s.submission_id for s in qualifying] == ["1"]


def test_backoff_policy_increases_exponentially_and_caps():
    policy = BackoffPolicy(base_seconds=30, max_seconds=600)
    assert policy.next_delay_seconds(1) == 30
    assert policy.next_delay_seconds(2) == 60
    assert policy.next_delay_seconds(3) == 120
    assert policy.next_delay_seconds(10) == 600
    assert policy.next_delay_seconds(1, retry_after_seconds=90) == 90
    # Never shorten a valid server Retry-After header
    assert policy.next_delay_seconds(1, retry_after_seconds=3600) == 3600


@respx.mock
def test_provider_parses_http_date_retry_after():
    from datetime import timedelta
    from email.utils import format_datetime

    future = datetime.now(UTC) + timedelta(minutes=10)
    respx.post(LEETCODE_GRAPHQL_URL).mock(
        return_value=httpx.Response(
            429, headers={"Retry-After": format_datetime(future, usegmt=True)}
        )
    )
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.RATE_LIMITED
    assert res.retry_after_seconds is not None and 540 <= res.retry_after_seconds <= 610


@respx.mock
def test_provider_returns_schema_error_on_unparseable_timestamp():
    payload = _ok_payload(
        subs=[
            {
                "id": "bad-ts",
                "title": "Two Sum",
                "titleSlug": "two-sum",
                "timestamp": "not-a-timestamp",
            }
        ]
    )
    respx.post(LEETCODE_GRAPHQL_URL).mock(return_value=httpx.Response(200, json=payload))
    res = LeetCodeGraphQLProvider().fetch_recent_accepted("ViranshJ14")
    assert res.status == ProviderStatus.SCHEMA_ERROR
    assert res.submissions == []


def test_manual_evidence_import_accepts_valid_and_rejects_non_accepted(tmp_path: Path):
    evidence = {
        "username": "ViranshJ14",
        "submissions": [
            {
                "id": "m-1",
                "title": "Two Sum",
                "title_slug": "two-sum",
                "status": "Accepted",
                "timestamp": int(datetime(2026, 12, 24, 17, 0, 0, tzinfo=UTC).timestamp()),
            },
            {
                "id": "m-2",
                "title": "Bad Attempt",
                "title_slug": "bad-attempt",
                "status": "Wrong Answer",
                "timestamp": int(datetime(2026, 12, 24, 17, 5, 0, tzinfo=UTC).timestamp()),
            },
        ],
    }
    p = tmp_path / "evidence.json"
    p.write_text(json.dumps(evidence), encoding="utf-8")
    imported = load_manual_evidence_file(p, expected_username="ViranshJ14")
    assert len(imported) == 1
    assert imported[0].source == "manual_import"
    assert imported[0].submission_id == "m-1"


def test_manual_evidence_import_rejects_wrong_user(tmp_path: Path):
    p = tmp_path / "bad.json"
    p.write_text(json.dumps({"username": "OtherUser", "submissions": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="username"):
        load_manual_evidence_file(p, expected_username="ViranshJ14")
