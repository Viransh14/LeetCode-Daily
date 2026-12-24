# LeetCode Daily

[![Download](https://img.shields.io/badge/Download-Windows-orange?style=for-the-badge&logo=windows)](https://github.com/Viransh14/LeetCode-Daily/releases/latest)

A lightweight, native Windows 10/11 desktop reminder and automatic submission verifier for completing **one accepted LeetCode problem every day at 22:00 IST (`Asia/Kolkata`)**.

Built with **Python 3.12**, **PySide6**, **httpx**, **SQLite**, **Pydantic**, **`zoneinfo`/`tzdata`**, **`platformdirs`**, and **PyInstaller** — completely free, local-first, with no LLM, paid API, or cloud backend.

## Features
- **Silent system tray startup** at Windows login via per-user Task Scheduler (no admin required).
- **Automatic IST verification** via LeetCode's public GraphQL `recentAcSubmissionList` endpoint (`ViranshJ14` by default), normalized to `Asia/Kolkata`.
  - No unnecessary polling before 22:00 IST (checks on startup, resume/clock change, scheduled time, and manual `Check Now`).
  - Active 60-second polling while the reminder is visible, with exponential backoff and HTTP 429 `Retry-After` handling.
  - Explicit **Verification Unavailable** state when offline or rate-limited — never fabricates completion.
  - Legitimate fallback JSON import for user-provided accepted-submission evidence.
- **Persistent, always-on-top dark reminder popup** inspired by LeetCode's dark palette (`#0D0D0D`, `#191919`, `#222222`, `#FFA116`, `#2CBB5D`).
  - Stays above normal windows without repeatedly stealing keyboard focus (`WindowDoesNotAcceptFocus` + `WA_ShowWithoutActivating`).
  - Draggable with remembered multi-monitor & DPI-safe coordinates (recovers automatically when a monitor is disconnected).
  - Ordinary close button cannot permanently dismiss a pending reminder.
  - Restrained fade/shake/progress animations respecting Windows reduced-motion settings.
  - Automatically displays completion feedback and hides ~3 seconds after an accepted submission is verified.
- **Midnight IST rollover & overdue carry-over:** Finalizes yesterday honestly as `completed`, `missed`, or `unavailable`; keeps yesterday's missed reminder visible as overdue for the new day without counting today's submission toward yesterday.
- **Dashboard & local SQLite history:** Current/longest streaks, completed/missed/unavailable counts, monthly rate, 12-week IST contribution heatmap, recent accepted problems, provider health, next reminder, and CSV/JSON exports.
- **Full user control:** Confirmed **Emergency Exit** in both the reminder window and system tray terminates normally, stops workers, preserves all data, records an `emergency_exit` event, and never marks today completed.

## Quick Commands (Windows PowerShell)
```powershell
# Run automated lint + test suite
.\scripts\test.ps1

# Run live smoke test against leetcode.com
.\scripts\test.ps1 -Live

# Launch from source in isolated test mode at 22:05 IST
.\scripts\run-dev.ps1 -TestMode -FakeTime "2026-12-24T22:05:00+05:30"

# Launch from source showing the dashboard
.\scripts\run-dev.ps1 -Dashboard

# Package standalone executable
.\scripts\build.ps1

# Install per-user app, Start Menu shortcut, and login startup task
.\scripts\install.ps1

# Check / remove startup task
.\scripts\check-startup.ps1
.\scripts\remove-startup.ps1

# Uninstall (preserves user data by default; add -RemoveUserData to delete)
.\scripts\uninstall.ps1
```

## Documentation
- [ARCHITECTURE.md](ARCHITECTURE.md) — Module layout, data flow, timezone & security contracts
- [PROJECT_PLAN.md](PROJECT_PLAN.md) — Milestones and exit criteria
- [INSTALLATION.md](INSTALLATION.md) — Build, install, startup, testing, and uninstall guide
- [SECURITY.md](SECURITY.md) — Privacy, least-privilege execution, SmartScreen notes, dependencies
- [TEST_REPORT.md](TEST_REPORT.md) — Real automated, live-provider, Windows, and performance results
- [CHANGELOG.md](CHANGELOG.md) — Version history
