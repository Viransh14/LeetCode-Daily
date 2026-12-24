"""Background Qt worker running Windows Task Scheduler status checks off the UI thread."""

from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, QThread, Signal, Slot

from leetcode_daily.windows.startup import StartupStatus, check_startup_status

logger = logging.getLogger(__name__)
_DRAINING_THREADS: set[QThread] = set()


class _StartupStatusTask(QObject):
    finished = Signal(object)  # StartupStatus

    def __init__(self, check_fn: Callable[[], StartupStatus]) -> None:
        super().__init__()
        self._check_fn = check_fn

    @Slot()
    def run(self) -> None:
        try:
            status = self._check_fn()
        except Exception as exc:
            logger.exception("Unexpected error checking Windows startup task")
            status = StartupStatus(
                registered=False,
                task_name="LeetCodeDaily",
                state="Error",
                detail=f"Unexpected error: {type(exc).__name__}",
            )
        self.finished.emit(status)


class StartupStatusRunner(QObject):
    """Runs synchronous PowerShell startup-status checks off the Qt UI thread."""

    status_ready = Signal(object)  # StartupStatus

    def __init__(
        self,
        *,
        check_fn: Callable[[], StartupStatus] = check_startup_status,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._check_fn = check_fn
        self._thread: QThread | None = None
        self._task: _StartupStatusTask | None = None
        self._draining_threads: list[QThread] = []

    @property
    def is_running(self) -> bool:
        return self._thread is not None

    def trigger(self) -> bool:
        """Start a background startup-status check if none is active."""
        if self._thread is not None:
            return False

        thread = QThread(self)
        task = _StartupStatusTask(self._check_fn)
        task.moveToThread(thread)

        thread.started.connect(task.run)
        task.finished.connect(self.status_ready.emit)
        task.finished.connect(thread.quit)
        task.finished.connect(task.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        thread.finished.connect(thread.deleteLater)

        self._thread = thread
        self._task = task
        thread.start()
        return True

    @Slot()
    def _on_thread_finished(self) -> None:
        self._thread = None
        self._task = None

    def stop(self, timeout_ms: int = 2500) -> None:
        """Wait gracefully for any in-flight PowerShell check without destroying running QThread."""
        thread = self._thread
        if thread is None:
            return
        thread.quit()
        if not thread.wait(timeout_ms):
            logger.warning(
                "Startup status check still finishing after %dms; detaching safely until exit.",
                timeout_ms,
            )
            thread.setParent(None)
            _DRAINING_THREADS.add(thread)
            thread.finished.connect(lambda t=thread: _DRAINING_THREADS.discard(t))
