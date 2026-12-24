"""Native Windows power-resume and system time-change event listener."""

from __future__ import annotations

import ctypes
import sys
from collections.abc import Callable

from PySide6.QtCore import QAbstractNativeEventFilter

WM_POWERBROADCAST = 0x0218
PBT_APMRESUMEAUTOMATIC = 0x0012
PBT_APMRESUMESUSPEND = 0x0007
WM_TIMECHANGE = 0x001E
SPI_GETCLIENTAREAANIMATION = 0x1042


def system_prefers_reduced_motion() -> bool:
    """Query Windows client-area animation preference (returns False on non-Windows)."""
    if sys.platform != "win32":
        return False
    try:
        enabled = ctypes.c_int(1)
        ok = ctypes.windll.user32.SystemParametersInfoW(
            SPI_GETCLIENTAREAANIMATION,
            0,
            ctypes.byref(enabled),
            0,
        )
        if ok:
            return enabled.value == 0
    except Exception:
        return False
    return False


class _MSG(ctypes.Structure):
    _fields_ = [
        ("hwnd", ctypes.c_void_p),
        ("message", ctypes.c_uint),
        ("wParam", ctypes.c_size_t),
        ("lParam", ctypes.c_ssize_t),
        ("time", ctypes.c_uint),
        ("pt_x", ctypes.c_long),
        ("pt_y", ctypes.c_long),
    ]


class WindowsPowerEventFilter(QAbstractNativeEventFilter):
    """Detects Windows sleep/hibernation resume and system clock changes."""

    def __init__(
        self,
        *,
        on_resume: Callable[[], None],
        on_time_change: Callable[[], None],
    ) -> None:
        super().__init__()
        self._on_resume = on_resume
        self._on_time_change = on_time_change

    def nativeEventFilter(self, event_type, message):  # type: ignore[override]
        if sys.platform != "win32" or event_type != b"windows_generic_MSG":
            return False, 0
        try:
            msg_ptr = int(message)
            msg = ctypes.cast(msg_ptr, ctypes.POINTER(_MSG)).contents
            if msg.message == WM_POWERBROADCAST and msg.wParam in (
                PBT_APMRESUMEAUTOMATIC,
                PBT_APMRESUMESUSPEND,
            ):
                self._on_resume()
            elif msg.message == WM_TIMECHANGE:
                self._on_time_change()
        except Exception:
            return False, 0
        return False, 0
