"""Purposeful, interruptible Qt animations following ui-animation motion rules.

- Routine UI transitions stay under 300ms using decisive ease-out curves.
- Animations retarget smoothly on interruption instead of stacking.
- Honors both user reduced-motion setting and Windows SPI_GETCLIENTAREAANIMATION.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QProgressBar, QWidget

from leetcode_daily.windows.power import system_prefers_reduced_motion


def should_reduce_motion(user_setting: bool = False) -> bool:
    return bool(user_setting) or system_prefers_reduced_motion()


def fade_in_window(
    widget: QWidget,
    *,
    duration_ms: int = 200,
    reduced_motion: bool = False,
) -> QPropertyAnimation | None:
    """Smoothly fade a popup window in without blocking interaction."""
    existing = getattr(widget, "_active_fade_anim", None)
    if existing is not None:
        existing.stop()

    if reduced_motion:
        widget.setWindowOpacity(1.0)
        return None

    widget.setWindowOpacity(0.0)
    anim = QPropertyAnimation(widget, b"windowOpacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._active_fade_anim = anim  # type: ignore[attr-defined]
    anim.start()
    return anim


def fade_out_window(
    widget: QWidget,
    *,
    duration_ms: int = 160,
    reduced_motion: bool = False,
    on_finished: Callable[[], None] | None = None,
) -> QPropertyAnimation | None:
    """Asymmetric fast fade-out exit transition."""
    existing = getattr(widget, "_active_fade_anim", None)
    if existing is not None:
        existing.stop()

    if reduced_motion:
        widget.setWindowOpacity(0.0)
        if on_finished is not None:
            on_finished()
        return None

    anim = QPropertyAnimation(widget, b"windowOpacity", widget)
    anim.setDuration(duration_ms)
    anim.setStartValue(widget.windowOpacity())
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    if on_finished is not None:
        anim.finished.connect(on_finished)
    widget._active_fade_anim = anim  # type: ignore[attr-defined]
    anim.start()
    return anim


def shake_widget_subtle(
    widget: QWidget,
    *,
    amplitude: int = 7,
    duration_ms: int = 220,
    reduced_motion: bool = False,
) -> QPropertyAnimation | None:
    """Brief horizontal damped shake signaling that close is blocked while pending."""
    if reduced_motion:
        return None

    existing = getattr(widget, "_active_shake_anim", None)
    if existing is not None:
        existing.stop()
        origin = getattr(widget, "_shake_origin", widget.pos())
        widget.move(origin)

    origin = widget.pos()
    widget._shake_origin = origin  # type: ignore[attr-defined]

    anim = QPropertyAnimation(widget, b"pos", widget)
    anim.setDuration(duration_ms)
    anim.setKeyValueAt(0.0, origin)
    anim.setKeyValueAt(0.2, origin + QPoint(-amplitude, 0))
    anim.setKeyValueAt(0.45, origin + QPoint(amplitude, 0))
    anim.setKeyValueAt(0.7, origin + QPoint(-amplitude // 2, 0))
    anim.setKeyValueAt(0.88, origin + QPoint(amplitude // 2, 0))
    anim.setKeyValueAt(1.0, origin)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    widget._active_shake_anim = anim  # type: ignore[attr-defined]
    anim.start()
    return anim


def animate_progress(
    bar: QProgressBar,
    target_value: int,
    *,
    duration_ms: int = 260,
    reduced_motion: bool = False,
) -> QPropertyAnimation | None:
    """Smoothly tween progress bar value toward target_value."""
    existing = getattr(bar, "_active_prog_anim", None)
    if existing is not None:
        existing.stop()

    if reduced_motion:
        bar.setValue(target_value)
        return None

    anim = QPropertyAnimation(bar, b"value", bar)
    anim.setDuration(duration_ms)
    anim.setStartValue(bar.value())
    anim.setEndValue(target_value)
    anim.setEasingCurve(QEasingCurve.Type.OutQuart)
    bar._active_prog_anim = anim  # type: ignore[attr-defined]
    anim.start()
    return anim
