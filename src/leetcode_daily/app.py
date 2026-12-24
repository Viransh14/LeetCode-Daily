"""Qt application bootstrap and lifecycle wiring."""

from __future__ import annotations

import logging
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QApplication

from leetcode_daily.config import APP_NAME, APP_VERSION, get_app_paths, get_single_instance_key
from leetcode_daily.core.clock import IST, Clock, OffsetClock, SystemClock
from leetcode_daily.services.controller import AppController
from leetcode_daily.services.logging_setup import setup_logging
from leetcode_daily.storage.database import LocalDatabase
from leetcode_daily.windows.icon_gen import build_app_icon
from leetcode_daily.windows.power import WindowsPowerEventFilter
from leetcode_daily.windows.single_instance import SingleInstanceGuard

logger = logging.getLogger(__name__)


def _parse_fake_time(raw: str) -> datetime:
    dt = datetime.fromisoformat(raw)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=IST)
    return dt


def run_app(
    *,
    tray_mode: bool = True,
    open_dashboard: bool = False,
    show_reminder: bool = False,
    test_mode: bool = False,
    fake_time: str | None = None,
    data_dir: Path | None = None,
) -> int:
    """Initialize QApplication, single-instance lock, DB, controller, and event loop."""
    paths = get_app_paths(test_mode=test_mode, override_dir=data_dir)
    paths.ensure_dirs()
    setup_logging(paths.log_path)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(build_app_icon())

    instance_key = get_single_instance_key(test_mode=test_mode)
    guard = SingleInstanceGuard(instance_key)
    if not guard.acquire():
        logger.info("Another instance is already running; requested dashboard activation.")
        return 0

    clock: Clock
    if fake_time:
        clock = OffsetClock(_parse_fake_time(fake_time))
        logger.info("Running with OffsetClock anchored at %s.", fake_time)
    else:
        clock = SystemClock()

    db = LocalDatabase(paths.db_path)
    controller = AppController(
        db=db,
        paths=paths,
        clock=clock,
        app=app,
        test_mode=test_mode,
    )

    guard.activation_requested.connect(controller.open_dashboard)

    power_filter = WindowsPowerEventFilter(
        on_resume=controller.handle_system_resume,
        on_time_change=controller.handle_time_change,
    )
    app.installNativeEventFilter(power_filter)

    closed = {"done": False}

    def _close_db_once() -> None:
        if not closed["done"]:
            closed["done"] = True
            db.close()

    def _quit_cleanly() -> None:
        app.removeNativeEventFilter(power_filter)
        controller.shutdown()
        guard.release()
        _close_db_once()
        app.quit()

    controller.set_on_quit(_quit_cleanly)
    app.aboutToQuit.connect(controller.shutdown)

    controller.start(
        open_dashboard=open_dashboard or (not tray_mode and not show_reminder),
        show_reminder=show_reminder,
    )
    exit_code = app.exec()
    guard.release()
    _close_db_once()
    return int(exit_code)
