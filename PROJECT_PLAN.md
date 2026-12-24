# PROJECT_PLAN.md — LeetCode Daily

## Goal
Deliver a complete, tested, packaged, and installable native Windows desktop application that reminds `ViranshJ14` daily at 22:00 IST (`Asia/Kolkata`) to complete at least one accepted LeetCode problem, automatically verifies completion every 60 seconds while active, tracks streaks locally in SQLite, starts silently at login via Task Scheduler, and preserves full user control including a confirmed emergency exit.

## Milestones

| Phase | Milestone | Status | Exit Criteria |
| --- | --- | --- | --- |
| 1 | Environment, live API validation & docs | Done | `recentAcSubmissionList` verified live for `ViranshJ14`; Context7 docs fetched; architecture & plan committed |
| 2 | Core models, clock, scheduler, statistics & SQLite persistence (TDD) | In Progress | 100% deterministic tests passing for IST conversion, state machine, midnight rollover, overdue carry-over, streaks, migrations, deduplication, exports |
| 3 | LeetCode GraphQL provider, manual evidence fallback & async verifier worker | Pending | `respx` mocked tests (timeouts, 429 backoff, malformed JSON, offline, wrong user, old/duplicate AC) + live smoke test passing |
| 4 | Native PySide6 UI, system tray & purposeful animations | Pending | Reminder popup (always-on-top, non-focus-stealing, draggable, close-guard, multi-monitor safe, success fade), dashboard heatmap, settings, tray menu, `pytest-qt` tests |
| 5 | Windows integration & PowerShell scripts | Pending | Single-instance guard, `WM_POWERBROADCAST`/time-change listener, Task Scheduler scripts (`install/remove/check-startup.ps1`), icon generator, dev/test/build/install/uninstall scripts |
| 6 | Full QA, live app inspection, CodeRabbit review & fixes | Pending | All automated tests + ruff clean, real app launch & controlled-time reminder test, CodeRabbit review completed and issues fixed |
| 7 | PyInstaller packaging, performance measurement & approved install | Pending | Standalone `--onedir` GUI exe tested, CPU/RAM measured, startup registration & install verified (after approval), final documentation & `TEST_REPORT.md` updated |
