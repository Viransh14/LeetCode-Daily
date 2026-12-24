"""Unit tests for multi-monitor and DPI-safe window positioning."""

from __future__ import annotations

from leetcode_daily.core.models import WindowPosition
from leetcode_daily.windows.display import ScreenRect, resolve_safe_window_position


def test_default_position_is_bottom_right_with_margin():
    screens = [ScreenRect(name="MAIN", x=0, y=0, width=1920, height=1080)]
    x, y, name = resolve_safe_window_position(None, screens, 368, 320, edge_margin=24)
    assert name == "MAIN"
    assert x == 1920 - 368 - 24
    assert y == 1080 - 320 - 24


def test_saved_position_on_secondary_monitor_preserved():
    screens = [
        ScreenRect(name="MAIN", x=0, y=0, width=1920, height=1080),
        ScreenRect(name="EXT", x=1920, y=0, width=1920, height=1080),
    ]
    saved = WindowPosition(x=2200, y=300, screen_name="EXT")
    x, y, name = resolve_safe_window_position(saved, screens, 368, 320)
    assert name == "EXT"
    assert x == 2200
    assert y == 300


def test_disconnected_monitor_repositions_safely_to_primary():
    screens = [ScreenRect(name="MAIN", x=0, y=0, width=1920, height=1080)]
    saved = WindowPosition(x=2500, y=200, screen_name="DISCONNECTED")
    x, y, name = resolve_safe_window_position(saved, screens, 368, 320, edge_margin=24)
    assert name == "MAIN"
    assert 0 <= x <= 1920 - 368
    assert 0 <= y <= 1080 - 320
