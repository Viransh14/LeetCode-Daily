"""Local rotating file logging with secret/token redaction."""

from __future__ import annotations

import logging
import re
from logging.handlers import RotatingFileHandler
from pathlib import Path

_SECRET_PATTERNS = [
    re.compile(r"(Authorization:\s*Bearer\s+)[^\s,;]+", re.IGNORECASE),
    re.compile(r"(LEETCODE_SESSION\s*=\s*)[^\s;]+", re.IGNORECASE),
    re.compile(r"(csrftoken\s*=\s*)[^\s;]+", re.IGNORECASE),
    re.compile(r"(cookie\s*[:=]\s*)[^\s;]+", re.IGNORECASE),
    re.compile(r"(password\s*[:=]\s*)[^\s,;]+", re.IGNORECASE),
    re.compile(r"(token\s*[:=]\s*)[^\s,;]+", re.IGNORECASE),
]


class RedactionFilter(logging.Filter):
    """Scrubs potential tokens, cookies, and authorization headers from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:
            return True
        scrubbed = msg
        for pattern in _SECRET_PATTERNS:
            scrubbed = pattern.sub(r"\1[REDACTED]", scrubbed)
        if scrubbed != msg:
            record.msg = scrubbed
            record.args = ()
        return True


def setup_logging(log_path: Path, *, level: int = logging.INFO) -> logging.Logger:
    """Configure local rotating file logging with redaction."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger("leetcode_daily")
    root.setLevel(level)

    # Avoid duplicate handlers if called multiple times
    existing = [
        h for h in root.handlers if isinstance(h, RotatingFileHandler)
    ]
    if existing:
        return root

    handler = RotatingFileHandler(
        str(log_path),
        maxBytes=2 * 1024 * 1024,
        backupCount=3,
        encoding="utf-8",
    )
    handler.setLevel(level)
    handler.addFilter(RedactionFilter())
    handler.setFormatter(
        logging.Formatter(
            "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
    )
    root.addHandler(handler)
    return root
