# Requirements

- **R1 (Startup & Tray):** Silent startup on Windows login via Task Scheduler (per-user, no admin); single instance; full system tray menu.
- **R2 (Scheduling & TZ):** `Asia/Kolkata` via `zoneinfo`/`tzdata`; 22:00 IST reminder; catch-up after sleep/offline/restart; midnight IST finalization and overdue carry-over.
- **R3 (Verification):** Live LeetCode GraphQL accepted-submission verification (`recentAcSubmissionList`) with 60s active polling, no pre-reminder polling, backoff, rate-limit handling, deduplication, and explicit unavailable state; manual JSON evidence fallback.
- **R4 (Reminder Popup):** Compact always-on-top dark popup, non-focus-stealing, draggable, remembers position across multi-monitor/DPI, close button blocked while pending, auto-dismiss ~3s after verified AC.
- **R5 (Emergency Exit):** Confirmed exit from tray & settings; stops workers, preserves DB, never marks completion, logs exit event, no auto-relaunch in same session.
- **R6 (Persistence & Stats):** SQLite with schema versioning & atomic migrations; CSV/JSON export; dashboard with honest streaks, missed/unavailable separation, and heatmap.
- **R7 (Packaging & QA):** TDD core, unit/integration/UI/Windows tests, ruff clean, CodeRabbit review, PyInstaller standalone executable, install/uninstall scripts, docs.
