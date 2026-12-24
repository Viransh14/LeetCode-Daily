# PROJECT_PLAN.md — LeetCode Daily

## Goal
Deliver a complete, tested, packaged, and installable native Windows desktop application that reminds `ViranshJ14` daily at 22:00 IST (`Asia/Kolkata`) to complete at least one accepted LeetCode problem, automatically verifies completion every 60 seconds while active, tracks streaks locally in SQLite, starts silently at login via Task Scheduler, and preserves full user control including a confirmed emergency exit.

## Milestones

| Phase | Milestone | Status | Exit Criteria |
| --- | --- | --- | --- |
| 1 | Environment, live API validation & docs | Done | `recentAcSubmissionList` verified live for `ViranshJ14`; Context7 docs fetched; architecture & plan committed |
| 2 | Core models, clock, scheduler, statistics & SQLite persistence (TDD) | Done | Deterministic tests passing for IST conversion, state machine, midnight rollover, snooze, streaks, migrations, deduplication, exports |
| 3 | LeetCode GraphQL provider, manual fallback, async verifier worker | Done | `respx` mocked tests (timeouts, 429 Retry-After, HTTP-date, malformed JSON, offline, wrong user, unparseable timestamp) + live smoke test passing |
| 4 | Native PySide6 UI, theme, animations, system tray | Done | Reminder popup, dashboard heatmap, settings, tray menu, reduced-motion animations, `pytest-qt` tests passing |
| 5 | Windows integration & PowerShell scripts | Done | Atomic `QLockFile`+`QLocalServer` guard, `WM_POWERBROADCAST`/time-change listener, Task Scheduler scripts, icon generator, build/install/uninstall scripts |
| 6 | Full verification, CodeRabbit review & fixes | Done | Ruff clean, 63/63 automated + 1/1 live tests passing, CodeRabbit reviewed 32 files and all 11 real findings fixed with regression tests |
| 7 | PyInstaller packaging, performance measurement & approved install | Done | Installed to `%LOCALAPPDATA%\Programs\LeetCodeDaily\`, Start Menu shortcut created, Task Scheduler `LeetCodeDaily` verified `Ready` (`RunLevel Limited`), running live in tray (`96.9 MB` RAM, `0 s` idle CPU) |
