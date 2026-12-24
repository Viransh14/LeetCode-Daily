"""Windows system tray integration with state-aware icons and context menu."""

from __future__ import annotations

from PySide6.QtCore import QObject, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from leetcode_daily.config import APP_NAME, LEETCODE_PROBLEMSET_URL
from leetcode_daily.core.models import ProviderStatus, ReminderMode
from leetcode_daily.windows.icon_gen import build_app_icon


class AppSystemTray(QObject):
    """Wraps QSystemTrayIcon with required LeetCode Daily actions and status tooltips."""

    open_dashboard_requested = Signal()
    check_now_requested = Signal()
    show_reminder_requested = Signal()
    settings_requested = Signal()
    startup_status_requested = Signal()
    emergency_exit_requested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._tray = QSystemTrayIcon(self)
        self._tray.setIcon(build_app_icon())
        self._tray.setToolTip(f"{APP_NAME} — Starting...")

        self._menu = QMenu()
        self._act_dashboard = QAction("Open Dashboard", self._menu)
        self._act_leetcode = QAction("Open LeetCode", self._menu)
        self._act_check = QAction("Check Submission Now", self._menu)
        self._act_show_reminder = QAction("Show Reminder", self._menu)
        self._act_settings = QAction("Settings", self._menu)
        self._act_startup = QAction("Startup Status", self._menu)
        self._act_exit = QAction("Emergency Exit", self._menu)

        self._act_dashboard.triggered.connect(self.open_dashboard_requested.emit)
        self._act_leetcode.triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl(LEETCODE_PROBLEMSET_URL))
        )
        self._act_check.triggered.connect(self.check_now_requested.emit)
        self._act_show_reminder.triggered.connect(self.show_reminder_requested.emit)
        self._act_settings.triggered.connect(self.settings_requested.emit)
        self._act_startup.triggered.connect(self.startup_status_requested.emit)
        self._act_exit.triggered.connect(self.emergency_exit_requested.emit)

        self._menu.addAction(self._act_dashboard)
        self._menu.addAction(self._act_leetcode)
        self._menu.addSeparator()
        self._menu.addAction(self._act_check)
        self._menu.addAction(self._act_show_reminder)
        self._menu.addSeparator()
        self._menu.addAction(self._act_settings)
        self._menu.addAction(self._act_startup)
        self._menu.addSeparator()
        self._menu.addAction(self._act_exit)

        self._tray.setContextMenu(self._menu)
        self._tray.activated.connect(self._on_activated)

    def show(self) -> None:
        self._tray.show()

    def hide(self) -> None:
        self._tray.hide()

    def is_available(self) -> bool:
        return QSystemTrayIcon.isSystemTrayAvailable()

    def notify(self, title: str, message: str, *, duration_ms: int = 4000) -> None:
        if self._tray.isVisible() and QSystemTrayIcon.supportsMessages():
            self._tray.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                duration_ms,
            )

    def update_status(
        self,
        *,
        mode: ReminderMode,
        provider_status: ProviderStatus,
        reminder_time: str,
    ) -> None:
        if mode == ReminderMode.COMPLETED:
            badge = "#2CBB5D"
            tooltip = f"{APP_NAME} — Completed today"
        elif provider_status == ProviderStatus.OFFLINE:
            badge = "#A0A0A0"
            tooltip = f"{APP_NAME} — Offline (verification unavailable)"
        elif mode == ReminderMode.VERIFICATION_UNAVAILABLE:
            badge = "#FFC01E"
            tooltip = f"{APP_NAME} — Verification unavailable"
        elif mode == ReminderMode.OVERDUE:
            badge = "#EF4743"
            tooltip = f"{APP_NAME} — Overdue: solve 1 accepted problem today"
        elif mode == ReminderMode.PENDING:
            badge = "#FFA116"
            tooltip = f"{APP_NAME} — Pending: goal not yet completed"
        else:
            badge = None
            tooltip = f"{APP_NAME} — Next reminder at {reminder_time} IST"

        self._tray.setIcon(build_app_icon(badge_color=badge))
        self._tray.setToolTip(tooltip)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.DoubleClick,
            QSystemTrayIcon.ActivationReason.Trigger,
        ):
            self.open_dashboard_requested.emit()
