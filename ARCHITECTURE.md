# ARCHITECTURE.md — LeetCode Daily

## Overview
LeetCode Daily is a native Python + PySide6 Windows desktop application structured with strict separation of concerns, zero external backend, and zero UI-thread network I/O.

```text
+-------------------------------------------------------------------+
|                         PySide6 UI Layer                          |
|  SystemTray  |  ReminderWindow  |  DashboardWindow  |  Settings   |
+---------------------------------+---------------------------------+
                                  | Qt signals / slots
+---------------------------------v---------------------------------+
|                      AppController (services/)                    |
|  Heartbeat QTimer (30s) | Poll QTimer (60s while active)          |
|  Power/TimeChange Filter | Notifications | Single-instance guard  |
+----------+---------------------+----------------------+-----------+
           |                     |                      |
+----------v----------+ +--------v-----------+ +--------v-----------+
|  Pure Core (core/)  | | VerifierWorker     | | LocalDatabase      |
|  Clock (IST)        | | (QThread + httpx)  | | (SQLite WAL)       |
|  StateMachine       | | LeetCodeGraphQL    | | Schema migrations  |
|  Statistics         | | ManualEvidence     | | Atomic commits     |
|  Pydantic Models    | | Backoff / Health   | | CSV / JSON export  |
+---------------------+ +--------------------+ +--------------------+
```

## Module Responsibilities
- `config.py`: App identity, fixed defaults (`ViranshJ14`, `Asia/Kolkata`, `22:00`, target `1`, poll `60s`), `platformdirs` data/log paths (with isolated temp paths in `--test-mode`).
- `core/clock.py`: `Clock` protocol (`now_utc`, `now_ist`, `today_ist`, `monotonic`), `SystemClock`, `FixedClock`, and `OffsetClock` for deterministic testing and `--fake-time` dev mode.
- `core/models.py`: Strict Pydantic v2 models (`AppSettings`, `AcceptedSubmission`, `DailyRecord`, `DailyStatus`, `ReminderState`, `ProviderHealth`, `VerificationOutcome`, `WindowPosition`, `ReminderEvent`, `DashboardSnapshot`).
- `core/scheduler.py`: Pure deterministic `ReminderStateMachine` handling:
  - Silent before reminder time (`22:00 IST`)
  - Show reminder at/after `22:00 IST` if `completed_count < daily_target`
  - Explicit `verification_unavailable` state when evidence cannot be verified (never claims confirmed incomplete)
  - Catch-up after sleep, shutdown, offline period, or login after `22:00 IST`
  - Midnight IST rollover: finalizes yesterday (`completed`, `missed`, or `unavailable`), resets today's counters, keeps reminder visible with `is_overdue=True` until a new accepted submission on the new IST day is verified
  - Emergency exit recording (never marks completed)
- `core/statistics.py`: Pure streak calculations derived strictly from verified calendar-day records; separates `unavailable` days from `missed` days; computes monthly completion rate and calendar heatmap cells.
- `providers/leetcode.py`: Queries `https://leetcode.com/graphql/` (`matchedUser` + `recentAcSubmissionList`). Verified live on 2026-12-24 returning accepted-only submissions with `id`, `title`, `titleSlug`, `timestamp`, and `matchedUser.username`. Implements timeouts, Pydantic validation, exponential backoff, HTTP 429 `Retry-After`, offline detection, and provider health reporting.
- `providers/manual.py`: Legitimate fallback importing user-provided JSON accepted-submission evidence (`source="manual_import"`), validated for username, submission ID, timestamp, and accepted status.
- `storage/database.py`: SQLite (WAL mode, foreign keys, `schema_version` migrations) storing settings, verified submissions (`UNIQUE(provider, submission_id)`), daily records, reminder events, emergency-exit events, provider health, and window position. Transactions guarantee submission + daily record consistency.
- `services/verifier.py`: Dedicated worker thread executing network requests via `httpx` and emitting typed Qt signals back to `AppController`.
- `services/controller.py`: Wires clock, state machine, DB, worker, tray, popup, dashboard, settings, notifications, and power events. Enforces no unnecessary polling before reminder time; polls every `verification_interval_seconds` while active.
- `services/logging_setup.py`: Local rotating file logging with regex redaction of sensitive keys/tokens.
- `ui/`: LeetCode-inspired dark QSS theme (`#0D0D0D`, `#191919`, `#222222`, `#FFA116`, `#2CBB5D`, `#F5F5F5`, `#A0A0A0`, `#303030`), purposeful `QPropertyAnimation` helpers respecting reduced-motion, frameless non-focus-stealing always-on-top reminder popup, dashboard with custom `QPainter` heatmap, settings dialog, and system tray.
- `windows/`: `QLocalServer` single-instance guard, multi-monitor DPI-safe clamping, `WM_POWERBROADCAST` + `WM_TIMECHANGE` native event filter, Task Scheduler integration, Windows notifications, and programmatic `.ico`/`.png` icon generation.

## Time-Zone & Evidence Contract
- All timestamps are stored internally as UTC epoch seconds and ISO-8601 UTC strings, and normalized to `Asia/Kolkata` via `zoneinfo.ZoneInfo("Asia/Kolkata")` backed by `tzdata`.
- LeetCode's `userCalendar.submissionCalendar` buckets by UTC midnight and is **never** used to decide IST daily completion.
- Qualification rule: `username` matches configured user (case-insensitive), submission comes from accepted-only contract (or validated manual import with `status == "Accepted"`), timestamp converts to today's IST date, and `(provider, submission_id)` is unique. Re-solving an already-solved problem qualifies when a new accepted submission timestamp falls on today's IST date.

## Security & Control Boundaries
- Least-privilege per-user execution; no admin required.
- No browser cookies, passwords, tokens, or profiles accessed.
- No kiosk mode, keyboard hooks, process locks, or anti-termination measures.
- HTTPS with standard TLS certificate verification.
- Packaging uses PyInstaller `--onedir --windowed` for reliable startup, low AV false positives, and fast launch.
