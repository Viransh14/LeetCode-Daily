"""Integration tests for background VerificationRunner QThread."""

from __future__ import annotations

from datetime import UTC, datetime

from leetcode_daily.core.models import ProviderStatus, VerificationResult
from leetcode_daily.services.verifier import VerificationRunner


class _StubProvider:
    name = "stub"

    def fetch_recent_accepted(self, username: str, limit: int = 20) -> VerificationResult:
        return VerificationResult(
            provider=self.name,
            status=ProviderStatus.OK,
            checked_at_utc=datetime.now(UTC),
            username=username,
            submissions=[],
        )


def test_verifier_runner_emits_result_on_background_thread(qtbot):
    runner = VerificationRunner(_StubProvider())
    with qtbot.waitSignal(runner.result_ready, timeout=3000) as blocker:
        assert runner.trigger("ViranshJ14", limit=5) is True
    result = blocker.args[0]
    assert result.status == ProviderStatus.OK
    assert result.username == "ViranshJ14"
    runner.stop()
