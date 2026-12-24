"""Background Qt worker running submission verification off the UI thread."""

from __future__ import annotations

import logging

from PySide6.QtCore import QObject, QThread, Signal, Slot

from leetcode_daily.core.models import VerificationResult
from leetcode_daily.providers.base import SubmissionProvider

logger = logging.getLogger(__name__)


class _VerificationTask(QObject):
    finished = Signal(object)  # VerificationResult

    def __init__(self, provider: SubmissionProvider, username: str, limit: int) -> None:
        super().__init__()
        self._provider = provider
        self._username = username
        self._limit = limit

    @Slot()
    def run(self) -> None:
        try:
            result = self._provider.fetch_recent_accepted(self._username, limit=self._limit)
        except Exception as exc:
            from datetime import UTC, datetime

            from leetcode_daily.core.models import ProviderStatus

            logger.exception("Unexpected error during background verification")
            result = VerificationResult(
                provider=getattr(self._provider, "name", "unknown"),
                status=ProviderStatus.UNAVAILABLE,
                checked_at_utc=datetime.now(UTC),
                username=self._username,
                error_message=f"Unexpected error: {type(exc).__name__}",
            )
        self.finished.emit(result)


class VerificationRunner(QObject):
    """Manages non-overlapping background verification threads."""

    result_ready = Signal(object)  # VerificationResult
    busy_changed = Signal(bool)

    def __init__(self, provider: SubmissionProvider, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._provider = provider
        self._thread: QThread | None = None
        self._task: _VerificationTask | None = None
        self._draining_threads: list[QThread] = []

    @property
    def is_running(self) -> bool:
        return self._thread is not None

    def trigger(self, username: str, *, limit: int = 20) -> bool:
        """Start a background verification if one is not already active or finalizing."""
        if self._thread is not None:
            return False

        thread = QThread(self)
        task = _VerificationTask(self._provider, username, limit)
        task.moveToThread(thread)

        thread.started.connect(task.run)
        task.finished.connect(self._on_finished)
        task.finished.connect(thread.quit)
        task.finished.connect(task.deleteLater)
        thread.finished.connect(self._on_thread_finished)
        thread.finished.connect(thread.deleteLater)

        self._thread = thread
        self._task = task
        self.busy_changed.emit(True)
        thread.start()
        return True

    @Slot(object)
    def _on_finished(self, result: object) -> None:
        self.result_ready.emit(result)

    @Slot()
    def _on_thread_finished(self) -> None:
        self._thread = None
        self._task = None
        self.busy_changed.emit(False)

    def stop(self, timeout_ms: int = 3000) -> None:
        """Gracefully wait for any in-flight verification thread without destroying running ones."""
        thread = self._thread
        if thread is None:
            return
        thread.quit()
        if not thread.wait(timeout_ms):
            logger.warning(
                "Verification thread still finishing after %dms; retaining ownership until exit.",
                timeout_ms,
            )
            self._draining_threads.append(thread)
            thread.finished.connect(
                lambda t=thread: (
                    self._draining_threads.remove(t) if t in self._draining_threads else None
                )
            )
