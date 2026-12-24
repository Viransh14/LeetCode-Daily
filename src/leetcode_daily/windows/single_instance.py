"""Single-instance enforcement using Qt QLocalServer (named pipe on Windows)."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket


class SingleInstanceGuard(QObject):
    """Ensures only one instance runs per user (and per mode: prod vs test)."""

    activation_requested = Signal()

    def __init__(self, server_name: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._server_name = server_name
        self._server: QLocalServer | None = None

    @property
    def server_name(self) -> str:
        return self._server_name

    def acquire(self) -> bool:
        """Attempt to become the primary instance. Returns False if another is active."""
        probe = QLocalSocket()
        probe.connectToServer(self._server_name)
        if probe.waitForConnected(250):
            probe.write(b"SHOW_DASHBOARD\n")
            probe.flush()
            probe.waitForBytesWritten(250)
            probe.disconnectFromServer()
            return False

        # Clean up stale socket/pipe name if a previous process crashed
        QLocalServer.removeServer(self._server_name)
        server = QLocalServer(self)
        server.newConnection.connect(self._handle_connection)
        if not server.listen(self._server_name):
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
