# TEST_REPORT.md — LeetCode Daily

All results below were recorded directly from real command executions on Windows 11 (`Python 3.12.10`, `PySide6 6.12.1`, `PyInstaller 6.22.3`). No skipped tests are counted as passed.

## 1. Automated Lint & Unit/Integration/UI Suite
- **Command:** `.venv\Scripts\ruff.exe check src tests`
  - **Result:** `All checks passed!` (0 errors)
- **Command:** `$env:QT_QPA_PLATFORM="offscreen"; .venv\Scripts\python.exe -m pytest -m "not live" -v`
  - **Result:** **`63 passed, 1 deselected in 3.06s`** (0 failures)
  - Earlier coverage pass (57 tests before CodeRabbit regression additions): **77% overall** (`models.py` 99%, `database.py` 99%, `statistics.py` 98%, `scheduler.py` 92%, `manual.py` 100%, `tray.py` 88%, `leetcode.py` 85%).

| Suite | Tests | Status |
| --- | --- | --- |
| `tests/unit/test_clock.py` | 5 | Passed |
| `tests/unit/test_models.py` | 5 | Passed |
| `tests/unit/test_scheduler.py` | 11 | Passed (includes midnight rollover + snooze regression) |
| `tests/unit/test_statistics.py` | 4 | Passed (includes gap-day incomplete-history regression) |
| `tests/unit/test_database.py` | 6 | Passed (includes cross-source deduplication + v1→v2 migration) |
| `tests/unit/test_leetcode_provider.py` | 13 | Passed (includes HTTP-date `Retry-After` + unparseable timestamp regression) |
| `tests/unit/test_logging.py` | 1 | Passed |
| `tests/unit/test_display.py` | 3 | Passed |
| `tests/integration/test_controller.py` | 6 | Passed (includes username switch + stale result discard regression) |
| `tests/integration/test_exports.py` | 1 | Passed |
| `tests/integration/test_verifier_worker.py` | 1 | Passed |
| `tests/ui/test_reminder_window.py` | 3 | Passed |
| `tests/ui/test_dashboard_window.py` | 1 | Passed |
| `tests/ui/test_settings_dialog.py` | 1 | Passed |
| `tests/ui/test_tray.py` | 1 | Passed |
| `tests/windows/test_single_instance.py` | 1 | Passed |

## 2. Live Provider Smoke Test
- **Endpoint:** `POST https://leetcode.com/graphql/` (`matchedUser` + `recentAcSubmissionList`, no auth, no cookies)
- **Command:** `.venv\Scripts\python.exe -m pytest -m live -v`
- **Result:** **`1 passed, 57 deselected in 1.59s`**
- Confirmed HTTP 200 JSON response for `ViranshJ14` returning accepted submissions with `id`, `title`, `titleSlug`, `timestamp`, and matching `matchedUser.username`.

## 3. CodeRabbit CLI Review & Resolutions
- **Command:** `coderabbit.exe review --agent --base-commit a2a5583... --dir src` (free CLI allowance; 32 files reviewed; binary icon files excluded)
- **Status:** `review_completed` (`13` minor findings, `13` unverified findings)
- **Real bugs verified and fixed:**
  1. `ui/animations.py`: Restored `_shake_origin` only when interrupting a running shake animation; switched all 4 animation helpers to `DeleteWhenStopped` + cleanup callback and skipped animating unchanged `QProgressBar` values.
  2. `ui/reminder_window.py`: Cancelled any active fade-out and restored opacity before raising in `show_with_motion()`.
  3. `providers/leetcode.py`: Never shorten valid server `Retry-After` delays; added HTTP-date `Retry-After` parsing; return `SCHEMA_ERROR` if any submission timestamp fails parsing or is nonpositive.
  4. `core/scheduler.py`: Preserved unexpired snooze deadlines across midnight rollover (and retained `overdue_from_date` when snoozed at midnight); added `replace_evidence()` for account switches.
  5. `core/statistics.py`: Flagged `has_incomplete_history = True` when missing calendar gap days exist inside the recorded history window.
  6. `services/verifier.py`: Reserved runner while `_thread is not None` until `_on_thread_finished`; retained ownership of any timed-out draining threads instead of destroying running `QThread` objects.
  7. `services/controller.py`: Account-scoped counts/recent/total queries; discarded stale in-flight verification results after username switch; scoped `last_ok` strictly to `today` IST; removed 365-day cap on lifetime dashboard statistics.
  8. `storage/database.py`: Deduplicated same `(LOWER(username), submission_id)` across `manual_import` and `leetcode_graphql`; removed 5,000/1,000 row caps from CSV/JSON exports.
  9. `windows/single_instance.py`: Added atomic `QLockFile` election prior to `QLocalServer.listen()` to prevent simultaneous-launch races.
  10. `windows/icon_gen.py`: Checked boolean return values from both `QPixmap.save()` calls and raised `OSError` on failure.
  11. `app.py`: Executed `controller.shutdown()` before closing SQLite and guarded against double-close.
- **Verified non-issues / documented notes:**
  - `tzdata` on Windows: Confirmed bundled and working inside frozen `LeetCodeDaily.exe`.
  - `windows/startup.py`: Synchronous PowerShell calls run only on explicit user clicks (`Settings` / `Startup Status`); moving to an async worker is a minor future UX enhancement.
  - `storage/database.py`: Sticky `completed` status if user raises `daily_target` mid-day is noted as a known behavior (raising target after completion does not retroactively un-complete an already-earned day).

## 4. Packaged Executable Test & Performance
- **Artifact:** `dist\LeetCodeDaily\LeetCodeDaily.exe` (`--onedir --windowed`, `134.7 MB`)
- **Live packaged test (`--test-mode --tray --fake-time 2026-12-24T21:55:00+05:30`):**
  - Process stayed healthy (`HasExited: False`), zero console window.
  - **Observed RAM:** `114.6 MB` WorkingSet / `60.3 MB` Private.
  - **Observed idle CPU (5s window):** `0 s` (0.0%).
  - **Real SQLite verification inside frozen exe:** `provider_health = [('leetcode_graphql', 'ok', 0)]`, 11 genuine IST daily records populated from LeetCode's public `recentAcSubmissionList` (`2026-12-24` marked `completed` with 2 verified submissions: `Add Two Numbers`, `Two Sum`).
- **Sandbox 403 resilience test:** Gracefully transitioned to `unavailable` with `consecutive=1, backoff=30s` and zero crashes.

## 6. Final Targeted Refinement Verification (Post-Review)
- **Automated suite:** `$env:QT_QPA_PLATFORM="offscreen"; .venv\Scripts\python.exe -m pytest -m "not live" -v` → **`72 passed, 1 deselected in 2.94s`** (0 failures, 0 warnings).
- **Stability stress test:** 10/10 consecutive runs of `tests/integration/test_controller.py` on `offscreen` passed after refactoring `ui/animations.py` to reuse a single parent-owned `QPropertyAnimation` per property and stopping animations on close.
- **Live provider smoke test:** `.venv\Scripts\python.exe -m pytest -m live -v` → **`1 passed, 72 deselected in 2.05s`**.
- **Ruff lint:** `.venv\Scripts\ruff.exe check src tests` → **`All checks passed!`**.
- **Targeted CodeRabbit CLI review (`--uncommitted --include-untracked --fresh`):** `review_completed` across 13 files (`1` major finding, `3` unverified findings):
  - **Major fixed:** `storage/database.py` — check `completed_count >= target_count` *before* preserving `finalized = 1` so late accepted evidence promotes `MISSED`/`UNAVAILABLE` finalized days to `COMPLETED`.
  - **Hardened:** `storage/database.py` — recount both old and new IST dates if a `manual_import` upgraded by `provider_verified` shifts across midnight.
  - **Hardened:** `services/startup_worker.py` — detach timed-out draining `QThread` safely into module-level `_DRAINING_THREADS` until `finished`.
  - **Verified:** `tests/integration/test_controller.py` — confirmed cancelled completion dismiss timer stays visible past 50 ms delay after raising `daily_target`.
- **Additional verified behaviors (automated + simulated):**
  1. Raising `daily_target` after completion clears sticky `completed` status for unfinalized days (`reconcile_daily_target` + upsert SQL).
  2. PowerShell `check_startup_status()` executes exclusively via `StartupStatusRunner` off the Qt UI thread.
  3. Bounded `recentAcSubmissionList` saturation (`len >= 20`) prevents false `MISSED` classification on days `<= oldest_covered_date` (marks `UNAVAILABLE`).
  4. `manual_import` entries are counted separately from `provider_verified`, labeled `"Manual Import (unverified)"` / `"IMPORTED"` in Dashboard & Reminder, and upgraded in place when later confirmed online.
  5. `Show Reminder` preview (`force_show_reminder`) does not mutate `daily_records`, `verified_submissions`, or `emergency_exit_events`, and clears `_manual_show_requested` when closed before 22:00.
  6. Note on live API cap: `ViranshJ14` currently returns 14 accepted submissions even with `limit=50` (below LeetCode's server-side cap of 20).

## 7. Critical Bug Fix — Repeated Completion Popup
- **Root cause (confirmed from live production SQLite `reminder_events` rows 1–38):**
  - `AppController.force_show_reminder()` set a sticky `self._manual_show_requested = True` flag that was coupled directly to `evaluate_now()` (`elif decision.should_show_reminder or self._manual_show_requested:`).
  - Once triggered in the earlier build (`284ff62`, before `closed_by_user` existed), **every 30-second `_heartbeat_timer` tick** re-called `self._reminder.show_with_motion()` and wrote `('reminder_shown', 'completed')` every 30.0 s (38 rows from `07:04:08Z` to `07:22:38Z`), even though today was `2/1 completed` at `12:37 IST`.
  - Additionally, completion notification acknowledgements (`_completed_notified_days`) lived only in memory rather than persisted per `(username, ist_date, daily_target)` in SQLite.
- **Fix implemented:**
  - Deleted `self._manual_show_requested` completely from `services/controller.py`; `evaluate_now()` never calls `show_with_motion()` unless `decision.should_show_reminder` is genuinely `True`.
  - Added persisted idempotent acknowledgement helpers (`is_completion_acknowledged`, `acknowledge_completion`) in `storage/database.py` keyed by `completion_ack:<lower_username>:<ist_date>:<daily_target>`, and scoped `ReminderStateMachine._completed_notified_keys` to `(username, ist_date, daily_target)`.
  - Added `manual_preview` state on `ReminderWindow` so manual previews and completed/pre-22:00 popups always close cleanly via `×`, cancel any pending `_dismiss_timer`, and never reopen on ticks or API responses.
- **Verification:**
  - **Ruff:** `All checks passed!`
  - **Automated suite (`offscreen`):** **`83 passed, 1 deselected in 7.02s`** (0 warnings, includes 11 new `QEvent.Show`-counting tests in `tests/integration/test_popup_suppression.py`).
  - **Live provider smoke test:** **`1 passed, 83 deselected in 2.01s`**.
  - **Targeted CodeRabbit CLI review (`--uncommitted --include-untracked --fresh`):** `review_completed`, **`0` findings** across all 5 changed files.
  - **Isolated transition check (temp DB, controlled clock):** `shows=1, notifies=1, events=[('completed_verified', 'Isolated Test Problem'), ('reminder_shown', 'pending')]`.
  - **Actual Windows live observation (via `Start-ScheduledTask -TaskName "LeetCodeDaily"`):**
    - `dist\LeetCodeDaily\LeetCodeDaily.exe` and installed exe SHA-256 exact match: `A1F44F8B92BA2487A194837E37A68E8B4118724A00CB3F0C4987CDC7B18C8AE9`.
    - Observed **`PID 24428`** continuously for **3 min 43 sec** (`13:05:00` → `13:08:43 IST`, 7+ heartbeat cycles): `MainWindowHandle: 0`, `MainWindowTitle: ""`, `RAM_MB: 33 MB` (`Private_MB: 52 MB`, `CPU: 1.75 s`).
    - `POST_MAX_EVENT_ID: 38` (**0 new `reminder_shown` events**), `POST_SUBS: 14`, `POST_DAILY: 11`, `POST_TODAY: ('2026-12-24', 1, 2, 'completed', 'ok', '2026-12-24T07:35:02.874591+00:00')`, `POST_HEALTH: ('leetcode_graphql', 'ok', ..., 0)`.

## 5. Post-Approval Installation & Startup Verification
- **Installed executable:** `C:\Users\viran\AppData\Local\Programs\LeetCodeDaily\LeetCodeDaily.exe`
- **Start Menu shortcut:** `C:\Users\viran\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\LeetCode Daily.lnk` (verified `True`)
- **Windows Task Scheduler task:** `LeetCodeDaily` (`State: Ready`, `User: viran`, `RunLevel: Limited`, `--tray`) — idempotency verified by running `scripts\install-startup.ps1` twice and confirming clean state with `scripts\check-startup.ps1`.
- **Post-refinement upgrade verification:**
  - `dist\LeetCodeDaily\LeetCodeDaily.exe` and `C:\Users\viran\AppData\Local\Programs\LeetCodeDaily\LeetCodeDaily.exe` SHA-256 match verified (`6E521E7A4797A52586E9155EC59F12598549B422C2086AD9DBAA328D1C5B43C6`).
  - Task Scheduler `LeetCodeDaily` points to `C:\Users\viran\AppData\Local\Programs\LeetCodeDaily\LeetCodeDaily.exe --tray` (`State: Ready`, `RunLevel: Limited`).
  - SQLite DB preserved identically across upgrade: `settings` unchanged, `verified_submissions = 14`, `daily_records = 11`, `today = ('2026-12-24', 1, 2, 'completed', 'ok')`, `provider_health = ('leetcode_graphql', 'ok', 0)`.
  - Installed tray process running silently (`PID 36912`, `97.1 MB` WorkingSet / `52.1 MB` Private).
  - Hardened `scripts\install.ps1` to wait cleanly for process exit before copying files during upgrade.
- **Bug caught during real PowerShell 5.1 install test:** Replaced UTF-8 em-dash in `scripts\install.ps1` with plain ASCII `-`; verified all 8 PowerShell scripts now have `0` non-ASCII characters.
