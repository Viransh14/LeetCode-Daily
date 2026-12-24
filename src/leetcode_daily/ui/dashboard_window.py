"""Dashboard window with honest stats, custom QPainter heatmap, and history tables."""

from __future__ import annotations

from datetime import datetime

from PySide6.QtCore import QRectF, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from leetcode_daily.config import APP_NAME, LEETCODE_PROBLEMSET_URL
from leetcode_daily.core.models import (
    AcceptedSubmission,
    DailyRecord,
    DailyStatus,
    DashboardStats,
    HeatmapCell,
    ProviderHealth,
)
from leetcode_daily.windows.icon_gen import build_app_icon


class ContributionHeatmap(QWidget):
    """Minimal rounded-square 12-week IST completion heatmap."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cells: list[HeatmapCell] = []
        self.setMinimumHeight(124)

    def set_cells(self, cells: list[HeatmapCell]) -> None:
        self._cells = list(cells)
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        if not self._cells:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        cols = 12
        rows = 7
        gap = 5
        left_pad = 4
        top_pad = 4
        usable_w = max(1, self.width() - 2 * left_pad - (cols - 1) * gap)
        usable_h = max(1, self.height() - 2 * top_pad - (rows - 1) * gap)
        cell_size = max(8, min(18, usable_w // cols, usable_h // rows))

        colors = {
            DailyStatus.COMPLETED: QColor("#2CBB5D"),
            DailyStatus.MISSED: QColor("#EF4743"),
            DailyStatus.UNAVAILABLE: QColor("#525252"),
            DailyStatus.PENDING: QColor("#222222"),
        }

        visible = self._cells[-(cols * rows) :]
        offset_start = max(0, (cols * rows) - len(visible))
        for idx, cell in enumerate(visible):
            pos = offset_start + idx
            col = pos // rows
            row = pos % rows
            x = left_pad + col * (cell_size + gap)
            y = top_pad + row * (cell_size + gap)
            rect = QRectF(x, y, cell_size, cell_size)
            c = colors.get(cell.status, QColor("#222222"))
            if not cell.in_history_window and cell.status == DailyStatus.PENDING:
                c = QColor("#1D1D1D")
            p.setPen(QColor("#303030"))
            p.setBrush(c)
            p.drawRoundedRect(rect, 3.0, 3.0)
        p.end()


def _make_stat_card(title: str, value_obj_name: str = "StatValue") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setObjectName("Card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(14, 12, 14, 12)
    lay.setSpacing(4)
    lbl = QLabel(title)
    lbl.setObjectName("Muted")
    val = QLabel("0")
    val.setObjectName(value_obj_name)
    lay.addWidget(lbl)
    lay.addWidget(val)
    return card, val


class DashboardWindow(QWidget):
    """Main desktop dashboard opened from the system tray."""

    check_now_requested = Signal()
    settings_requested = Signal()
    show_reminder_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"{APP_NAME} — Dashboard")
        self.setWindowIcon(build_app_icon())
        self.resize(880, 680)
        self._build_ui()

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Top header bar
        header = QHBoxLayout()
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel(f"{APP_NAME} Dashboard")
        title.setStyleSheet("font-size: 20px; font-weight: 700;")
        self._user_lbl = QLabel("User: ViranshJ14  •  Asia/Kolkata (IST)")
        self._user_lbl.setObjectName("Muted")
        title_col.addWidget(title)
        title_col.addWidget(self._user_lbl)
        header.addLayout(title_col, 1)

        solve_btn = QPushButton("Open LeetCode")
        solve_btn.setObjectName("PrimaryButton")
        solve_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(LEETCODE_PROBLEMSET_URL))
        )
        check_btn = QPushButton("Check Now")
        check_btn.clicked.connect(self.check_now_requested.emit)
        remind_btn = QPushButton("Show Reminder")
        remind_btn.clicked.connect(self.show_reminder_requested.emit)
        settings_btn = QPushButton("Settings")
        settings_btn.clicked.connect(self.settings_requested.emit)

        header.addWidget(solve_btn)
        header.addWidget(check_btn)
        header.addWidget(remind_btn)
        header.addWidget(settings_btn)
        root.addLayout(header)

        # Incomplete history notice (honest statistics)
        self._history_note = QLabel(
            "Note: Historical tracking reflects only days observed by LeetCode Daily "
            "or explicitly imported. Missing prior dates are never fabricated."
        )
        self._history_note.setObjectName("Muted")
        self._history_note.setWordWrap(True)
        root.addWidget(self._history_note)

        # Stats grid
        stats_grid = QGridLayout()
        stats_grid.setSpacing(10)
        c1, self._cur_streak = _make_stat_card("Current Streak", "AccentValue")
        c2, self._best_streak = _make_stat_card("Longest Streak", "StatValue")
        c3, self._completed_days = _make_stat_card("Completed Days", "SuccessValue")
        c4, self._missed_days = _make_stat_card("Missed Days", "StatValue")
        c5, self._monthly_rate = _make_stat_card("Monthly Rate", "StatValue")
        c6, self._total_subs = _make_stat_card("Verified Submissions", "StatValue")

        for i, card in enumerate((c1, c2, c3, c4, c5, c6)):
            stats_grid.addWidget(card, i // 3, i % 3)
        root.addLayout(stats_grid)

        # Middle row: Heatmap + Provider/Schedule status
        mid = QHBoxLayout()
        mid.setSpacing(12)

        hm_card = QFrame()
        hm_card.setObjectName("Card")
        hm_lay = QVBoxLayout(hm_card)
        hm_lay.setContentsMargins(14, 12, 14, 12)
        hm_title = QLabel("Calendar Heatmap (Last 12 Weeks — IST)")
        hm_title.setStyleSheet("font-weight: 600;")
        self._heatmap = ContributionHeatmap()
        legend = QLabel(
            "Green: Completed  •  Red: Missed  •  Grey: Unavailable  •  Dark: Pending/Unrecorded"
        )
        legend.setObjectName("Muted")
        hm_lay.addWidget(hm_title)
        hm_lay.addWidget(self._heatmap)
        hm_lay.addWidget(legend)
        mid.addWidget(hm_card, 3)

        status_card = QFrame()
        status_card.setObjectName("Card")
        st_lay = QVBoxLayout(status_card)
        st_lay.setContentsMargins(14, 12, 14, 12)
        st_lay.setSpacing(6)
        st_title = QLabel("Schedule & Provider Health")
        st_title.setStyleSheet("font-weight: 600;")
        self._next_reminder_lbl = QLabel("Next reminder: --")
        self._provider_health_lbl = QLabel("Provider: Unknown")
        self._last_success_lbl = QLabel("Last success: --")
        self._unavailable_lbl = QLabel("Unavailable days: 0")
        self._unavailable_lbl.setObjectName("Muted")
        self._last_error_lbl = QLabel("")
        self._last_error_lbl.setObjectName("Muted")
        self._last_error_lbl.setWordWrap(True)
        st_lay.addWidget(st_title)
        st_lay.addWidget(self._next_reminder_lbl)
        st_lay.addWidget(self._provider_health_lbl)
        st_lay.addWidget(self._last_success_lbl)
        st_lay.addWidget(self._unavailable_lbl)
        st_lay.addWidget(self._last_error_lbl)
        st_lay.addStretch(1)
        mid.addWidget(status_card, 2)
        root.addLayout(mid)

        # Recent accepted problems table
        sub_hdr = QHBoxLayout()
        sub_lbl = QLabel("Recent Accepted Submissions")
        sub_lbl.setStyleSheet("font-weight: 600;")
        self._manual_note = QLabel("")
        self._manual_note.setObjectName("Muted")
        self._manual_note.setVisible(False)
        sub_hdr.addWidget(sub_lbl)
        sub_hdr.addStretch(1)
        sub_hdr.addWidget(self._manual_note)
        root.addLayout(sub_hdr)

        self._sub_table = QTableWidget(0, 4)
        self._sub_table.setHorizontalHeaderLabels(["IST Date", "Time", "Problem", "Source"])
        self._sub_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self._sub_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._sub_table.setAlternatingRowColors(True)
        self._sub_table.verticalHeader().setVisible(False)
        root.addWidget(self._sub_table, 2)

        # Daily completion history table
        hist_lbl = QLabel("Daily Completion History")
        hist_lbl.setStyleSheet("font-weight: 600;")
        root.addWidget(hist_lbl)

        self._hist_table = QTableWidget(0, 4)
        self._hist_table.setHorizontalHeaderLabels(
            ["IST Date", "Status", "Accepted / Target", "Provider"]
        )
        self._hist_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._hist_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self._hist_table.setAlternatingRowColors(True)
        self._hist_table.verticalHeader().setVisible(False)
        root.addWidget(self._hist_table, 1)

    def refresh(
        self,
        *,
        username: str,
        stats: DashboardStats,
        recent_submissions: list[AcceptedSubmission],
        daily_records: list[DailyRecord],
        provider_health: ProviderHealth | None,
        next_reminder_ist: datetime | None,
    ) -> None:
        self._user_lbl.setText(f"User: {username}  •  Asia/Kolkata (IST)")
        self._cur_streak.setText(str(stats.current_streak))
        self._best_streak.setText(str(stats.longest_streak))
        self._completed_days.setText(str(stats.completed_days))
        self._missed_days.setText(str(stats.missed_days))
        self._monthly_rate.setText(f"{stats.monthly_completion_rate * 100:.0f}%")
        self._total_subs.setText(str(stats.total_verified_submissions))
        if stats.total_manual_submissions > 0:
            self._manual_note.setText(
                f"+{stats.total_manual_submissions} manually imported (not independently verified)"
            )
            self._manual_note.setVisible(True)
        else:
            self._manual_note.setVisible(False)
        self._unavailable_lbl.setText(
            f"Unavailable days (excluded from missed): {stats.unavailable_days}"
        )
        self._history_note.setVisible(stats.has_incomplete_history)
        self._heatmap.set_cells(stats.heatmap)

        if next_reminder_ist is not None:
            self._next_reminder_lbl.setText(
                f"Next reminder: {next_reminder_ist.strftime('%Y-%m-%d %H:%M IST')}"
            )
        else:
            self._next_reminder_lbl.setText("Next reminder: --")

        if provider_health is not None:
            self._provider_health_lbl.setText(
                f"Provider: {provider_health.status.value.replace('_', ' ').title()}"
            )
            if provider_health.last_success_at_utc:
                ts_txt = provider_health.last_success_at_utc.strftime("%Y-%m-%d %H:%M UTC")
                self._last_success_lbl.setText(f"Last success: {ts_txt}")
            else:
                self._last_success_lbl.setText("Last success: Never")
            self._last_error_lbl.setText(provider_health.last_error or "")
        else:
            self._provider_health_lbl.setText("Provider: Unknown")
            self._last_success_lbl.setText("Last success: Never")
            self._last_error_lbl.setText("")

        self._sub_table.setRowCount(len(recent_submissions))
        for r, s in enumerate(recent_submissions):
            ist_dt = s.submitted_at_ist
            src_label = (
                "Verified (LeetCode)"
                if s.source == "provider_verified"
                else "Manual Import (unverified)"
            )
            self._sub_table.setItem(r, 0, QTableWidgetItem(ist_dt.strftime("%Y-%m-%d")))
            self._sub_table.setItem(r, 1, QTableWidgetItem(ist_dt.strftime("%H:%M IST")))
            self._sub_table.setItem(r, 2, QTableWidgetItem(s.title))
            self._sub_table.setItem(r, 3, QTableWidgetItem(src_label))

        self._hist_table.setRowCount(len(daily_records))
        for r, rec in enumerate(daily_records):
            self._hist_table.setItem(r, 0, QTableWidgetItem(rec.ist_date.isoformat()))
            self._hist_table.setItem(r, 1, QTableWidgetItem(rec.status.value.title()))
            self._hist_table.setItem(
                r, 2, QTableWidgetItem(f"{rec.completed_count} / {rec.target_count}")
            )
            self._hist_table.setItem(
                r, 3, QTableWidgetItem(rec.provider_status.value.replace("_", " ").title())
            )
