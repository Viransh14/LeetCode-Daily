"""Live smoke test against LeetCode's public GraphQL endpoint (opt-in with -m live)."""

from __future__ import annotations

import pytest

from leetcode_daily.core.models import ProviderStatus
from leetcode_daily.providers.leetcode import LeetCodeGraphQLProvider


@pytest.mark.live
def test_live_leetcode_provider_for_viranshj14():
    provider = LeetCodeGraphQLProvider(timeout_seconds=15.0)
    result = provider.fetch_recent_accepted("ViranshJ14", limit=5)
    assert result.status == ProviderStatus.OK, (
        f"Unexpected status: {result.status} ({result.error_message})"
    )
    assert len(result.submissions) >= 1
    first = result.submissions[0]
    assert first.username.lower() == "viranshj14"
    assert first.submission_id
    assert first.title
    assert first.title_slug
    assert first.timestamp_utc > 0
