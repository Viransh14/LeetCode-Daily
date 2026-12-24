"""Application constants, defaults, and Windows data directory resolution."""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_path

APP_NAME = "LeetCode Daily"
APP_DIR_NAME = "LeetCodeDaily"
APP_VERSION = "1.0.0"

DEFAULT_USERNAME = "ViranshJ14"
DEFAULT_TIMEZONE = "Asia/Kolkata"
DEFAULT_REMINDER_TIME = "22:00"
DEFAULT_DAILY_TARGET = 1
DEFAULT_VERIFICATION_INTERVAL_SECONDS = 60
DEFAULT_DISMISS_DELAY_MS = 3000
HEARTBEAT_INTERVAL_MS = 30_000
SLEEP_GAP_SECONDS = 120.0

LEETCODE_GRAPHQL_URL = "https://leetcode.com/graphql/"
LEETCODE_PROBLEMSET_URL = "https://leetcode.com/problemset/"
LEETCODE_PROBLEMS_URL = "https://leetcode.com/problems/"

SINGLE_INSTANCE_BASE_KEY = "LeetCodeDaily_SingleInstance"
TASK_SCHEDULER_NAME = "LeetCodeDaily"


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved per-user application storage paths."""

    data_dir: Path
    db_path: Path
    log_dir: Path
    log_path: Path
    export_dir: Path

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.export_dir.mkdir(parents=True, exist_ok=True)


def get_app_paths(*, test_mode: bool = False, override_dir: Path | None = None) -> AppPaths:
    """Return per-user Windows data paths, or isolated paths in test mode."""
    if override_dir is not None:
        base = override_dir
    elif test_mode:
        base = Path(tempfile.gettempdir()) / f"{APP_DIR_NAME}_TestMode"
    else:
        env_override = os.environ.get("LEETCODE_DAILY_DATA_DIR")
        base = Path(env_override) if env_override else user_data_path(APP_DIR_NAME, appauthor=False)

    log_dir = base / "Logs"
    return AppPaths(
        data_dir=base,
        db_path=base / "leetcode_daily.db",
        log_dir=log_dir,
        log_path=log_dir / "leetcode_daily.log",
        export_dir=base / "Exports",
    )


def get_single_instance_key(*, test_mode: bool = False) -> str:
    """Return a per-user local socket name isolated between prod and test mode."""
    user = "".join(ch for ch in os.environ.get("USERNAME", "user") if ch.isalnum() or ch == "_")
    suffix = "_test" if test_mode else ""
    return f"{SINGLE_INSTANCE_BASE_KEY}_{user}{suffix}"
