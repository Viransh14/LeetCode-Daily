"""Settings dialog with persistence, startup status, exports, manual import, and emergency exit."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QTime, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from leetcode_daily.config import APP_NAME
from leetcode_daily.core.models import AppSettings
from leetcode_daily.windows.icon_gen import build_app_icon
from leetcode_daily.windows.startup import StartupStatus


class SettingsDialog(QDialog):
    """Configures LeetCode Daily defaults, exports, evidence import, and emergency exit."""

    settings_saved = Signal(object)  # AppSettings
    export_json_requested = Signal(object)  # Path
    export_csv_requested = Signal(object)  # Path
    import_evidence_requested = Signal(object)  # Path
    reset_position_requested = Signal()
    emergency_exit_requested = Signal()
    startup_refresh_requested = Signal()

    def __init__(
        self,
        settings: AppSettings,
        *,
        startup_status: StartupStatus | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Settings")
        self.setWindowIcon(build_app_icon())
        self.setMinimumWidth(460)
        self._build_ui()
        self.load_settings(settings)
        if startup_status is not None:
            self.set_startup_status(startup_status)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)

        form_card = QFrame()
        form_card.setObjectName("Card")
        form = QFormLayout(form_card)
        form.setContentsMargins(14, 14, 14, 14)
        form.setSpacing(10)

        self._username = QLineEdit()
        self._reminder_time = QTimeEdit()
        self._reminder_time.setDisplayFormat("HH:mm")
        self._daily_target = QSpinBox()
        self._daily_target.setRange(1, 20)
        self._interval = QSpinBox()
        self._interval.setRange(15, 600)
        self._interval.setSuffix(" s")
        self._theme = QComboBox()
        self._theme.addItems(["dark", "light"])
        self._start_on_login = QCheckBox("Start silently on Windows login (Task Scheduler)")
        self._sound = QCheckBox("Play notification sound on completion")
        self._snooze = QCheckBox("Enable optional temporary snooze")
        self._reduced_motion = QCheckBox("Reduce UI animations")

        form.addRow("LeetCode Username", self._username)
        form.addRow("Reminder Time (IST)", self._reminder_time)
        form.addRow("Daily Target", self._daily_target)
        form.addRow("Verification Interval", self._interval)
        form.addRow("Theme", self._theme)
        form.addRow("", self._start_on_login)
        form.addRow("", self._sound)
        form.addRow("", self._snooze)
        form.addRow("", self._reduced_motion)
        root.addWidget(form_card)

        # Startup status card
        startup_card = QFrame()
        startup_card.setObjectName("Card")
        st_lay = QHBoxLayout(startup_card)
        st_lay.setContentsMargins(14, 10, 14, 10)
        self._startup_lbl = QLabel("Startup task: Unknown")
        self._startup_lbl.setObjectName("Muted")
        refresh_st_btn = QPushButton("Check Status")
        refresh_st_btn.clicked.connect(self.startup_refresh_requested.emit)
        st_lay.addWidget(self._startup_lbl, 1)
        st_lay.addWidget(refresh_st_btn)
        root.addWidget(startup_card)

        # Data & Position actions
        tools = QHBoxLayout()
        tools.setSpacing(8)
        exp_csv_btn = QPushButton("Export CSV")
        exp_csv_btn.clicked.connect(self._on_export_csv)
        exp_json_btn = QPushButton("Export JSON")
        exp_json_btn.clicked.connect(self._on_export_json)
        import_btn = QPushButton("Import Evidence")
        import_btn.clicked.connect(self._on_import_evidence)
        reset_pos_btn = QPushButton("Reset Position")
        reset_pos_btn.clicked.connect(self.reset_position_requested.emit)
        tools.addWidget(exp_csv_btn)
        tools.addWidget(exp_json_btn)
        tools.addWidget(import_btn)
        tools.addWidget(reset_pos_btn)
        root.addLayout(tools)

        # Bottom buttons
        bottom = QHBoxLayout()
        exit_btn = QPushButton("Emergency Exit")
        exit_btn.setObjectName("DangerButton")
        exit_btn.clicked.connect(self.emergency_exit_requested.emit)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("PrimaryButton")
        save_btn.clicked.connect(self._on_save)
        bottom.addWidget(exit_btn)
        bottom.addStretch(1)
        bottom.addWidget(cancel_btn)
        bottom.addWidget(save_btn)
        root.addLayout(bottom)

    def load_settings(self, settings: AppSettings) -> None:
        self._username.setText(settings.username)
        hh, mm = (int(p) for p in settings.reminder_time.split(":"))
        self._reminder_time.setTime(QTime(hh, mm))
        self._daily_target.setValue(settings.daily_target)
        self._interval.setValue(settings.verification_interval_seconds)
        idx = self._theme.findText(settings.theme)
        self._theme.setCurrentIndex(max(0, idx))
        self._start_on_login.setChecked(settings.start_on_login)
        self._sound.setChecked(settings.notification_sound)
        self._snooze.setChecked(settings.snooze_enabled)
        self._reduced_motion.setChecked(settings.reduced_motion)

    def set_startup_status(self, status: StartupStatus) -> None:
        if status.registered:
            self._startup_lbl.setText(
                f"Startup task ({status.task_name}): Registered ({status.state})"
            )
        else:
            self._startup_lbl.setText(f"Startup task ({status.task_name}): {status.state}")

    def build_settings(self) -> AppSettings:
        t = self._reminder_time.time()
        return AppSettings(
            username=self._username.text().strip(),
            reminder_time=f"{t.hour():02d}:{t.minute():02d}",
            daily_target=self._daily_target.value(),
            verification_interval_seconds=self._interval.value(),
            theme=self._theme.currentText(),
            start_on_login=self._start_on_login.isChecked(),
            notification_sound=self._sound.isChecked(),
            snooze_enabled=self._snooze.isChecked(),
            reduced_motion=self._reduced_motion.isChecked(),
        )

    def _on_save(self) -> None:
        try:
            updated = self.build_settings()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Settings", str(exc))
            return
        self.settings_saved.emit(updated)
        self.accept()

    def _on_export_csv(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export Verified Submissions (CSV)", "leetcode_daily.csv", "CSV Files (*.csv)"
        )
        if path:
            self.export_csv_requested.emit(Path(path))

    def _on_export_json(self) -> None:
        path, _ = QFileDialog.getSaveFileName(
            self, "Export LeetCode Daily Data (JSON)", "leetcode_daily.json", "JSON Files (*.json)"
        )
        if path:
            self.export_json_requested.emit(Path(path))

    def _on_import_evidence(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Import Accepted Submission Evidence (JSON)", "", "JSON Files (*.json)"
        )
        if path:
            self.import_evidence_requested.emit(Path(path))
