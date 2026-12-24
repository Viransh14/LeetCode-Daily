"""Unit tests for local log redaction filter."""

from __future__ import annotations

import logging

from leetcode_daily.services.logging_setup import RedactionFilter


def test_redaction_filter_scrubs_secrets():
    flt = RedactionFilter()
    rec = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="header Authorization: Bearer secret12345 LEETCODE_SESSION=abcdef cookie=xyz",
        args=(),
        exc_info=None,
    )
    assert flt.filter(rec) is True
    rendered = rec.getMessage()
    assert "secret12345" not in rendered
    assert "abcdef" not in rendered
    assert "[REDACTED]" in rendered
