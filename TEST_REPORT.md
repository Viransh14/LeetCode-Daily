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

## 5. Post-Approval Installation & Startup Verification
- **Installed executable:** `C:\Users\viran\AppData\Local\Programs\LeetCodeDaily\LeetCodeDaily.exe`
- **Start Menu shortcut:** `C:\Users\viran\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\LeetCode Daily.lnk` (verified `True`)
- **Windows Task Scheduler task:** `LeetCodeDaily` (`State: Ready`, `User: viran`, `RunLevel: Limited`, `--tray`) — idempotency verified by running `scripts\install-startup.ps1` twice and confirming clean state with `scripts\check-startup.ps1`.
- **Live installed process:** `LeetCodeDaily` running silently in tray (`PID 11176`, `96.9 MB` WorkingSet / `52.2 MB` Private).
- **Bug caught during real PowerShell 5.1 install test:** Replaced UTF-8 em-dash in `scripts\install.ps1` with plain ASCII `-`; verified all 8 PowerShell scripts now have `0` non-ASCII characters.
