"""CLI entrypoint for LeetCode Daily."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from leetcode_daily import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="leetcode-daily",
        description="LeetCode Daily — Windows desktop reminder and submission verifier.",
    )
    parser.add_argument("--version", action="version", version=f"LeetCode Daily {__version__}")
    parser.add_argument("--tray", action="store_true", help="Start silently in the system tray.")
    parser.add_argument("--dashboard", action="store_true", help="Open the dashboard on startup.")
    parser.add_argument(
        "--show-reminder",
        action="store_true",
        help="Show the reminder popup immediately.",
    )
    parser.add_argument(
        "--test-mode",
        action="store_true",
        help="Run isolated with a temporary database and separate single-instance socket.",
    )
    parser.add_argument(
        "--fake-time",
        type=str,
        default=None,
        help="ISO-8601 datetime (IST if naive) for testing without changing system clock.",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="Override application data directory.",
    )
    parser.add_argument(
        "--generate-icons",
        type=Path,
        default=None,
        help="Generate icon.png and icon.ico into the specified directory and exit.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.generate_icons is not None:
        from PySide6.QtGui import QGuiApplication

        from leetcode_daily.windows.icon_gen import generate_asset_icons

        _app = QGuiApplication.instance() or QGuiApplication([])
        png_path, ico_path = generate_asset_icons(args.generate_icons)
        print(f"Generated: {png_path}\nGenerated: {ico_path}")
        return 0

    from leetcode_daily.app import run_app

    return run_app(
        tray_mode=args.tray or (not args.dashboard and not args.show_reminder),
        open_dashboard=args.dashboard,
        show_reminder=args.show_reminder,
        test_mode=args.test_mode,
        fake_time=args.fake_time,
        data_dir=args.data_dir,
    )


if __name__ == "__main__":
    sys.exit(main())
