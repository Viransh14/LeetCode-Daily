"""Purposeful, interruptible Qt animations following ui-animation motion rules.

- Routine UI transitions stay under 300ms using decisive ease-out curves.
- Each widget reuses a single parent-owned QPropertyAnimation per property,
  eliminating allocation churn and stop/delete races while retargeting smoothly.
- Honors both user reduced-motion setting and Windows SPI_GETCLIENTAREAANIMATION.
"""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QAbstractAnimation, QEasingCurve, QPoint, QPropertyAnimation
from PySide6.QtWidgets import QProgressBar, QWidget
from shiboken6 import isValid as qt_is_valid

from leetcode_daily.windows.power import system_prefers_reduced_motion


def should_reduce_motion(user_setting: bool = False) -> bool:
    return bool(user_setting) or system_prefers_reduced_motion()


def _get_or_create_anim(
    widget: QWidget,
    attr_name: str,
    prop_name: bytes,
) -> QPropertyAnimation:
    anim = getattr(widget, attr_name, None)
    if anim is None or not qt_is_valid(anim):
        anim = QPropertyAnimation(widget, prop_name, widget)
        setattr(widget, attr_name, anim)
    return anim


def _disconnect_finished(anim: QPropertyAnimation) -> None:
    slot = getattr(anim, "_connected_finished_slot", None)
    if slot is not None:
        anim._connected_finished_slot = None  # type: ignore[attr-defined]
        anim.finished.disconnect(slot)


def stop_widget_animations(widget: QWidget) -> None:
    """Stop any active animations attached to widget without destroying them prematurely."""
    if not qt_is_valid(widget):
        return
    for attr in ("_active_fade_anim", "_active_shake_anim", "_active_prog_anim"):
        anim = getattr(widget, attr, None)
        if anim is not None and qt_is_valid(anim):
            _disconnect_finished(anim)
            anim.stop()


def fade_in_window(
    widget: QWidget,
    *,
    duration_ms: int = 200,
    reduced_motion: bool = False,
) -> QPropertyAnimation | None:
    """Smoothly fade a popup window in without blocking interaction."""
    anim = _get_or_create_anim(widget, "_active_fade_anim", b"windowOpacity")
    _disconnect_finished(anim)
    anim.stop()

    if reduced_motion:
        widget.setWindowOpacity(1.0)
        return None

    widget.setWindowOpacity(0.0)
    anim.setDuration(duration_ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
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
    anim = _get_or_create_anim(widget, "_active_fade_anim", b"windowOpacity")
    _disconnect_finished(anim)
    anim.stop()

    if reduced_motion:
        widget.setWindowOpacity(0.0)
        if on_finished is not None:
            on_finished()
        return None

    anim.setDuration(duration_ms)
    anim.setStartValue(widget.windowOpacity())
    anim.setEndValue(0.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    if on_finished is not None:
        slot = lambda: on_finished() if qt_is_valid(widget) else None  # noqa: E731
        anim._connected_finished_slot = slot  # type: ignore[attr-defined]
        anim.finished.connect(slot)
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

    anim = _get_or_create_anim(widget, "_active_shake_anim", b"pos")
    _disconnect_finished(anim)
    was_running = anim.state() == QAbstractAnimation.State.Running
    if was_running:
        anim.stop()
        origin = getattr(widget, "_shake_origin", widget.pos())
        widget.move(origin)
    else:
        anim.stop()
        origin = widget.pos()

    widget._shake_origin = origin  # type: ignore[attr-defined]
    anim.setDuration(duration_ms)
    anim.setKeyValueAt(0.0, origin)
    anim.setKeyValueAt(0.2, origin + QPoint(-amplitude, 0))
    anim.setKeyValueAt(0.45, origin + QPoint(amplitude, 0))
    anim.setKeyValueAt(0.7, origin + QPoint(-amplitude // 2, 0))
    anim.setKeyValueAt(0.88, origin + QPoint(amplitude // 2, 0))
    anim.setKeyValueAt(1.0, origin)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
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
    anim = _get_or_create_anim(bar, "_active_prog_anim", b"value")
    _disconnect_finished(anim)
    anim.stop()

    if reduced_motion or bar.value() == target_value:
        bar.setValue(target_value)
        return None

    anim.setDuration(duration_ms)
    anim.setStartValue(bar.value())
    anim.setEndValue(target_value)
    anim.setEasingCurve(QEasingCurve.Type.OutQuart)
    anim.start()
    return anim
