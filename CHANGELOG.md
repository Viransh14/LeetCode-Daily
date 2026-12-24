# Changelog

## 1.0.0 — 2026-12-24
### Added
- Initial production release of **LeetCode Daily** for Windows 10/11.
- Live public LeetCode GraphQL verification (`recentAcSubmissionList`) with `matchedUser` verification, timeouts, schema validation, exponential backoff, HTTP 429 `Retry-After`, offline detection, and deduplication.
- Fallback JSON importer for user-provided accepted-submission evidence (`source='manual_import'`).
- Pure deterministic `ReminderStateMachine` with injectable IST clock (`Asia/Kolkata` via `zoneinfo`/`tzdata`), 22:00 IST trigger, catch-up checks, sleep/resume handling, midnight finalization (`completed` / `missed` / `unavailable`), and overdue carry-over.
- Local SQLite persistence with WAL mode, schema versioning (`v2`), safe v1→v2 migration, atomic submission + daily-record transactions, emergency-exit event auditing, and CSV/JSON exports.
- Native PySide6 dark desktop UI inspired by LeetCode's palette: non-focus-stealing always-on-top draggable reminder popup, custom `QPainter` 12-week heatmap dashboard, settings dialog, purposeful reduced-motion-aware animations, and full system tray integration.
- Windows integration: atomic `QLockFile` + `QLocalServer` single-instance guard, multi-monitor DPI-safe clamping, `WM_POWERBROADCAST` / `WM_TIMECHANGE` listener, programmatic multi-resolution `.ico`/`.png` icon generator, per-user Task Scheduler scripts, and PyInstaller `--onedir --windowed` packaging + install/uninstall scripts.

### Fixed (CodeRabbit Review)
- Preserved unexpired snooze deadlines and overdue attribution across midnight rollover.
- Respected server `Retry-After` delays (never shortened) and added HTTP-date header parsing.
- Returned `SCHEMA_ERROR` on unparseable or nonpositive submission timestamps instead of silently returning an empty `OK` result.
- Scoped dashboard/completion evidence by configured username, discarded stale in-flight results on account switch, and removed the 365-day cap on lifetime statistics and 5,000/1,000 caps on exports.
- Deduplicated identical `(username, submission_id)` across `manual_import` and `leetcode_graphql`.
- Fixed `QPropertyAnimation` lifecycle (`DeleteWhenStopped`), shake origin restoration on drag, and fade-out cancellation on re-show.
- Hardened `VerificationRunner` thread reservation/shutdown safety, `QLockFile` single-instance election, `QPixmap.save()` error checking, and single DB close on exit.
