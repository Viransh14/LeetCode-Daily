"""Single-instance enforcement using atomic QLockFile + QLocalServer activation."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QLockFile, QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstanceGuard(QObject):
    """Ensures only one instance runs per user (and per mode: prod vs test)."""

    activation_requested = Signal()

    def __init__(self, server_name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server_name = server_name
        self._server: QLocalServer | None = None
        lock_path = Path(tempfile.gettempdir()) / f"{server_name}.lock"
        self._lock = QLockFile(str(lock_path))
        self._lock.setStaleLockTime(30_000)

    @property
    def server_name(self) -> str:
        return self._server_name

    def acquire(self) -> bool:
        """Atomically elect primary instance; notify existing instance if already running."""
        if not self._lock.tryLock(0):
            probe = QLocalSocket()
            probe.connectToServer(self._server_name)
            if probe.waitForConnected(250):
                probe.write(b"SHOW_DASHBOARD\n")
                probe.flush()
                probe.waitForBytesWritten(250)
                probe.disconnectFromServer()
            return False

        # Clean up stale socket/pipe name left behind by an unclean crash
        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        server.newConnection.connect(self._handle_connection)
        if not server.listen(self._server_name):
            self._lock.unlock()
            return False
        self._server = server
        return True

    def _handle_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            sock = self._server.nextPendingConnection()
            if sock is None:
                continue
            sock.waitForReadyRead(100)
            _ = bytes(sock.readAll())
            sock.disconnectFromServer()
            sock.deleteLater()
            self.activation_requested.emit()

    def release(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
        QLocalServer.removeServer(self._server_name)
        if self._lock.isLocked():
            self._lock.unlock()
