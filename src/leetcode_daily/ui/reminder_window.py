"""Persistent, always-on-top, non-focus-stealing daily reminder popup."""

from __future__ import annotations

from datetime import date, datetime

from PySide6.QtCore import QPoint, Qt, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from leetcode_daily.config import (
    APP_NAME,
    LEETCODE_PROBLEMS_URL,
    LEETCODE_PROBLEMSET_URL,
)
from leetcode_daily.core.models import (
    AcceptedSubmission,
    ProviderStatus,
    ReminderMode,
    WindowPosition,
)
from leetcode_daily.ui.animations import (
    animate_progress,
    fade_in_window,
    fade_out_window,
    shake_widget_subtle,
    should_reduce_motion,
    stop_widget_animations,
)
from leetcode_daily.windows.display import list_qt_screens, resolve_safe_window_position
from leetcode_daily.windows.icon_gen import build_app_icon, render_app_pixmap


class ReminderWindow(QWidget):
    """Compact dark floating popup that stays above windows without stealing focus."""

    check_now_requested = Signal()
    settings_requested = Signal()
    dashboard_requested = Signal()
    emergency_exit_requested = Signal()
    position_changed = Signal(object)  # WindowPosition
    closed_by_user = Signal()

    def __init__(self, *, reduced_motion: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reduced_motion = reduced_motion
        self._mode = ReminderMode.HIDDEN_BEFORE_TIME
        self._allow_close = False
        self._manual_preview = False
        self._placed = False
        self._drag_offset: QPoint | None = None

        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(build_app_icon())
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setFixedWidth(368)

        self._build_ui()

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 6, 6, 6)

        self._root = QFrame(self)
        self._root.setObjectName("ReminderRoot")
        self._root.setProperty("state", "pending")
        outer.addWidget(self._root)

        layout = QVBoxLayout(self._root)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(10)

        # Header row (drag handle)
        header = QHBoxLayout()
        header.setSpacing(8)

        icon_lbl = QLabel()
        icon_lbl.setPixmap(render_app_pixmap(24))
        icon_lbl.setFixedSize(24, 24)
        header.addWidget(icon_lbl)

        title_col = QVBoxLayout()
        title_col.setSpacing(0)
        self._app_lbl = QLabel(APP_NAME)
        self._app_lbl.setStyleSheet("font-weight: 700; font-size: 13px;")
        self._meta_lbl = QLabel("ViranshJ14  •  --")
        self._meta_lbl.setObjectName("Muted")
        title_col.addWidget(self._app_lbl)
        title_col.addWidget(self._meta_lbl)
        header.addLayout(title_col, 1)

        self._status_badge = QLabel("PENDING")
        self._status_badge.setObjectName("BadgeAccent")
        header.addWidget(self._status_badge)

        self._close_btn = QPushButton("×")
        self._close_btn.setObjectName("GhostIconButton")
        self._close_btn.setFixedSize(26, 26)
        self._close_btn.setToolTip("Complete today's goal or use Emergency Exit to close.")
        self._close_btn.clicked.connect(self.close)
        header.addWidget(self._close_btn)
        layout.addLayout(header)

        # Optional overdue banner
        self._overdue_banner = QLabel("")
        self._overdue_banner.setWordWrap(True)
        self._overdue_banner.setStyleSheet(
            "background-color: rgba(239, 71, 67, 0.14); color: #FF8E8B; "
            "border: 1px solid #EF4743; border-radius: 8px; padding: 6px 8px; font-size: 11px;"
        )
        self._overdue_banner.setVisible(False)
        layout.addWidget(self._overdue_banner)

        # Primary and supporting copy
        self._headline = QLabel("One problem. Every day.")
        self._headline.setObjectName("Headline")
        layout.addWidget(self._headline)

        self._subtitle = QLabel("You haven't completed today's coding goal yet.")
        self._subtitle.setObjectName("Muted")
        self._subtitle.setWordWrap(True)
        layout.addWidget(self._subtitle)

        # Verified problem feedback (hidden until verified)
        self._verified_lbl = QLabel("")
        self._verified_lbl.setWordWrap(True)
        self._verified_lbl.setStyleSheet(
            "color: #2CBB5D; font-weight: 600; font-size: 12px;"
        )
        self._verified_lbl.setVisible(False)
        layout.addWidget(self._verified_lbl)

        # Progress bar
        prog_row = QHBoxLayout()
        self._progress_lbl = QLabel("Today's goal: 0 / 1")
        self._progress_lbl.setStyleSheet("font-size: 12px; font-weight: 600;")
        self._streak_lbl = QLabel("Streak: 0  •  Best: 0")
        self._streak_lbl.setObjectName("Muted")
        prog_row.addWidget(self._progress_lbl)
        prog_row.addStretch(1)
        prog_row.addWidget(self._streak_lbl)
        layout.addLayout(prog_row)

        self._progress_bar = QProgressBar()
        self._progress_bar.setTextVisible(False)
        self._progress_bar.setRange(0, 100)
        self._progress_bar.setValue(0)
        self._progress_bar.setFixedHeight(8)
        layout.addWidget(self._progress_bar)

        # Status details row
        info_card = QFrame()
        info_card.setObjectName("ElevatedCard")
        info_layout = QVBoxLayout(info_card)
        info_layout.setContentsMargins(10, 7, 10, 7)
        info_layout.setSpacing(2)
        self._last_check_lbl = QLabel("Last checked: Not checked yet")
        self._last_check_lbl.setObjectName("Muted")
        self._provider_lbl = QLabel("Provider: Unknown")
        self._provider_lbl.setObjectName("Muted")
        info_layout.addWidget(self._last_check_lbl)
        info_layout.addWidget(self._provider_lbl)
        layout.addWidget(info_card)

        # Primary actions
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self._solve_btn = QPushButton("Solve a Problem")
        self._solve_btn.setObjectName("PrimaryButton")
        self._solve_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._solve_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(LEETCODE_PROBLEMSET_URL))
        )
        self._check_btn = QPushButton("Check Now")
        self._check_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._check_btn.clicked.connect(self.check_now_requested.emit)
        actions.addWidget(self._solve_btn, 2)
        actions.addWidget(self._check_btn, 1)
        layout.addLayout(actions)

        # Footer quick links
        footer = QHBoxLayout()
        footer.setSpacing(4)
        self._problems_btn = QPushButton("Problems")
        self._problems_btn.setObjectName("GhostIconButton")
        self._problems_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(LEETCODE_PROBLEMS_URL))
        )
        self._dashboard_btn = QPushButton("Dashboard")
        self._dashboard_btn.setObjectName("GhostIconButton")
        self._dashboard_btn.clicked.connect(self.dashboard_requested.emit)
        self._settings_btn = QPushButton("Settings")
        self._settings_btn.setObjectName("GhostIconButton")
        self._settings_btn.clicked.connect(self.settings_requested.emit)
        self._exit_btn = QPushButton("Emergency Exit")
        self._exit_btn.setObjectName("GhostIconButton")
        self._exit_btn.setStyleSheet("color: #EF4743; font-size: 11px;")
        self._exit_btn.clicked.connect(self.emergency_exit_requested.emit)

        footer.addWidget(self._problems_btn)
        footer.addWidget(self._dashboard_btn)
        footer.addWidget(self._settings_btn)
        footer.addStretch(1)
        footer.addWidget(self._exit_btn)
        layout.addLayout(footer)

    @property
    def mode(self) -> ReminderMode:
        return self._mode

    @property
    def headline_text(self) -> str:
        return self._headline.text()

    @property
    def subtitle_text(self) -> str:
        return self._subtitle.text()

    def set_reduced_motion(self, enabled: bool) -> None:
        self._reduced_motion = enabled

    def set_checking(self, busy: bool) -> None:
        self._check_btn.setEnabled(not busy)
        self._check_btn.setText("Checking..." if busy else "Check Now")

    @property
    def is_manual_preview(self) -> bool:
        return self._manual_preview

    def set_manual_preview(self, active: bool) -> None:
        self._manual_preview = bool(active)

    def stop_animations(self) -> None:
        stop_widget_animations(self)
        stop_widget_animations(self._progress_bar)

    def allow_programmatic_close(self) -> None:
        self._allow_close = True
        self.stop_animations()

    def place_safely(self, saved: WindowPosition | None) -> None:
        self.adjustSize()
        screens = list_qt_screens()
        x, y, _ = resolve_safe_window_position(
            saved, screens, self.width(), self.height()
        )
        self.move(x, y)
        self._placed = True

    def show_with_motion(self, saved: WindowPosition | None = None) -> None:
        if not self.isVisible():
            if saved is not None or not self._placed:
                self.place_safely(saved)
            self.show()
            fade_in_window(
                self,
                duration_ms=200,
                reduced_motion=should_reduce_motion(self._reduced_motion),
            )
        else:
            # Cancel any pending fade-out before raising so the window stays visible
            stop_widget_animations(self)
            self.setWindowOpacity(1.0)
            self.raise_()

    def hide_with_motion(self) -> None:
        if not self.isVisible():
            return
        fade_out_window(
            self,
            duration_ms=160,
            reduced_motion=should_reduce_motion(self._reduced_motion),
            on_finished=self.hide,
        )

    def update_state(
        self,
        *,
        username: str,
        ist_date: date,
        mode: ReminderMode,
        completed_count: int,
        target_count: int,
        current_streak: int,
        longest_streak: int,
        last_check_ist: datetime | None,
        provider_status: ProviderStatus,
        provider_detail: str = "",
        status_message: str = "",
        overdue_from_date: date | None = None,
        verified_submission: AcceptedSubmission | None = None,
    ) -> None:
        self._mode = mode
        self._meta_lbl.setText(f"{username}  •  {ist_date.isoformat()} IST")
        self._progress_lbl.setText(f"Today's goal: {completed_count} / {target_count}")
        self._streak_lbl.setText(f"Streak: {current_streak}  •  Best: {longest_streak}")

        pct = min(100, int((completed_count / max(1, target_count)) * 100))
        reduced = should_reduce_motion(self._reduced_motion)
        animate_progress(self._progress_bar, pct, reduced_motion=reduced)

        last_txt = (
            last_check_ist.strftime("%H:%M:%S IST")
            if last_check_ist is not None
            else "Not checked yet"
        )
        self._last_check_lbl.setText(f"Last checked: {last_txt}")

        prov_label = provider_status.value.replace("_", " ").title()
        if provider_detail:
            self._provider_lbl.setText(f"Provider: {prov_label} — {provider_detail}")
        else:
            self._provider_lbl.setText(f"Provider: {prov_label}")

        # Visual state mapping
        if mode == ReminderMode.COMPLETED:
            is_manual = (
                verified_submission is not None
                and verified_submission.source == "manual_import"
            )
            self._set_visual_state("success")
            if is_manual:
                self._status_badge.setText("IMPORTED")
                self._status_badge.setObjectName("Badge")
                self._headline.setText("Goal recorded (imported)")
                self._subtitle.setText(
                    "Completed via user-imported evidence (not independently verified)."
                )
            else:
                self._status_badge.setText("VERIFIED")
                self._status_badge.setObjectName("BadgeSuccess")
                self._headline.setText("Goal completed!")
                self._subtitle.setText("Great work. Hiding shortly.")
            self._overdue_banner.setVisible(False)
            if verified_submission is not None:
                t_str = verified_submission.submitted_at_ist.strftime("%H:%M IST")
                prefix = "Imported:" if is_manual else "✓"
                self._verified_lbl.setText(
                    f"{prefix} {verified_submission.title}  ({t_str})"
                )
                self._verified_lbl.setVisible(True)
            else:
                self._verified_lbl.setVisible(False)
        elif mode == ReminderMode.VERIFICATION_UNAVAILABLE:
            self._set_visual_state("unavailable")
            self._status_badge.setText("UNAVAILABLE")
            self._status_badge.setObjectName("Badge")
            self._headline.setText("One problem. Every day.")
            self._subtitle.setText(
                status_message
                or "Verification is temporarily unavailable. Status cannot be confirmed."
            )
            self._verified_lbl.setVisible(False)
            if overdue_from_date is not None:
                self._overdue_banner.setText(
                    f"Previous day ({overdue_from_date.isoformat()}) was recorded as unverified."
                )
                self._overdue_banner.setVisible(True)
            else:
                self._overdue_banner.setVisible(False)
        elif mode == ReminderMode.OVERDUE:
            self._set_visual_state("overdue")
            self._status_badge.setText("OVERDUE")
            self._status_badge.setObjectName("BadgeDanger")
            self._headline.setText("One problem. Every day.")
            self._subtitle.setText(
                status_message
                or "Start fresh today — solve one accepted problem to dismiss this reminder."
            )
            self._verified_lbl.setVisible(False)
            if overdue_from_date is not None:
                self._overdue_banner.setText(
                    f"History note: {overdue_from_date.isoformat()} was not completed. "
                    "A submission today counts for today only."
                )
                self._overdue_banner.setVisible(True)
            else:
                self._overdue_banner.setVisible(False)
        else:
            self._set_visual_state("pending")
            self._status_badge.setText("PENDING")
            self._status_badge.setObjectName("BadgeAccent")
            self._headline.setText("One problem. Every day.")
            self._subtitle.setText(
                status_message or "You haven't completed today's coding goal yet."
            )
            self._verified_lbl.setVisible(False)
            self._overdue_banner.setVisible(False)

        self._status_badge.style().unpolish(self._status_badge)
        self._status_badge.style().polish(self._status_badge)

    def _set_visual_state(self, state: str) -> None:
        self._root.setProperty("state", state)
        self._progress_bar.setProperty("state", state)
        for w in (self._root, self._progress_bar):
            w.style().unpolish(w)
            w.style().polish(w)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        # Never allow ordinary close to permanently dismiss a genuinely pending reminder.
        # Completed, pre-22:00, snoozed, and manual preview windows always close cleanly.
        if (
            not self._allow_close
            and not self._manual_preview
            and self._mode
            in {
                ReminderMode.PENDING,
                ReminderMode.OVERDUE,
                ReminderMode.VERIFICATION_UNAVAILABLE,
            }
        ):
            event.ignore()
            shake_widget_subtle(
                self,
                reduced_motion=should_reduce_motion(self._reduced_motion),
            )
            return
        self._manual_preview = False
        self.stop_animations()
        if not self._allow_close:
            self.closed_by_user.emit()
        super().closeEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            target = event.globalPosition().toPoint() - self._drag_offset
            self.move(target)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._drag_offset is not None:
            self._drag_offset = None
            scr = self.screen()
            scr_name = scr.name() if scr is not None else None
            self.position_changed.emit(
                WindowPosition(x=self.x(), y=self.y(), screen_name=scr_name)
            )
            event.accept()
            return
        super().mouseReleaseEvent(event)
