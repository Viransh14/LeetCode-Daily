"""Multi-monitor and DPI-safe window positioning helpers."""

from __future__ import annotations

from dataclasses import dataclass

from leetcode_daily.core.models import WindowPosition


@dataclass(frozen=True, slots=True)
class ScreenRect:
    """Logical coordinate rectangle of an available screen work area."""

    name: str
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def contains_overlap(
        self, wx: int, wy: int, ww: int, wh: int, *, min_visible: int = 80
    ) -> bool:
        overlap_w = min(wx + ww, self.right) - max(wx, self.x)
        overlap_h = min(wy + wh, self.bottom) - max(wy, self.y)
        return overlap_w >= min(min_visible, ww) and overlap_h >= min(min_visible, wh)

    def clamp(self, wx: int, wy: int, ww: int, wh: int, *, margin: int = 12) -> tuple[int, int]:
        min_x = self.x + margin
        min_y = self.y + margin
        max_x = max(min_x, self.right - ww - margin)
        max_y = max(min_y, self.bottom - wh - margin)
        return (
            max(min_x, min(wx, max_x)),
            max(min_y, min(wy, max_y)),
        )


def resolve_safe_window_position(
    saved: WindowPosition | None,
    screens: list[ScreenRect],
    window_width: int,
    window_height: int,
    *,
    edge_margin: int = 24,
) -> tuple[int, int, str | None]:
    """Return a safe (x, y, screen_name) guaranteed visible on an active monitor."""
    if not screens:
        return (edge_margin, edge_margin, None)

    primary = screens[0]

    if saved is not None:
        # Prefer the screen matching saved.screen_name if still connected
        if saved.screen_name:
            for scr in screens:
                if scr.name == saved.screen_name and scr.contains_overlap(
                    saved.x, saved.y, window_width, window_height
                ):
                    cx, cy = scr.clamp(saved.x, saved.y, window_width, window_height, margin=8)
                    return (cx, cy, scr.name)

        # Otherwise check if saved position overlaps any active screen
        for scr in screens:
            if scr.contains_overlap(saved.x, saved.y, window_width, window_height):
                cx, cy = scr.clamp(saved.x, saved.y, window_width, window_height, margin=8)
                return (cx, cy, scr.name)

    # Default / disconnected monitor recovery: bottom-right of primary screen
    default_x = primary.right - window_width - edge_margin
    default_y = primary.bottom - window_height - edge_margin
    cx, cy = primary.clamp(default_x, default_y, window_width, window_height, margin=edge_margin)
    return (cx, cy, primary.name)


def list_qt_screens() -> list[ScreenRect]:
    """Query active monitors from QGuiApplication in logical DPI-independent coordinates."""
    from PySide6.QtGui import QGuiApplication

    primary = QGuiApplication.primaryScreen()
    qt_screens = QGuiApplication.screens()
    ordered = []
    if primary is not None:
        ordered.append(primary)
    for scr in qt_screens:
        if scr is not primary:
            ordered.append(scr)

    result: list[ScreenRect] = []
    for scr in ordered:
        geo = scr.availableGeometry()
        result.append(
            ScreenRect(
                name=scr.name(),
                x=geo.x(),
                y=geo.y(),
                width=geo.width(),
                height=geo.height(),
            )
        )
    return result
