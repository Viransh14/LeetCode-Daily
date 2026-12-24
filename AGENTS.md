# AGENTS.md — LeetCode Daily

Repository guidance for coding agents and contributors.

## Project Summary
Native Windows 10/11 desktop reminder application (**LeetCode Daily**) built with Python 3.12, PySide6, httpx, SQLite, Pydantic, `zoneinfo`/`tzdata`, `platformdirs`, and PyInstaller.

- Default LeetCode user: `ViranshJ14`
- Time zone: `Asia/Kolkata` (IST)
- Reminder time: `22:00` IST
- Verification interval while reminder is active: `60` seconds
- Authoritative provider: `https://leetcode.com/graphql/` (`matchedUser` + `recentAcSubmissionList`, accepted-only contract, verified live on 2026-12-24 without authentication or cookies)

## Key Commands (Windows PowerShell)
- Run tests: `.\scripts\test.ps1` (or `.\.venv\Scripts\python.exe -m pytest`)
- Run live smoke test: `.\.venv\Scripts\python.exe -m pytest -m live`
- Lint / format check: `.\.venv\Scripts\ruff.exe check src tests`
- Run dev app: `.\scripts\run-dev.ps1`
- Build standalone package: `.\scripts\build.ps1`
- Startup task scripts: `.\scripts\install-startup.ps1`, `.\scripts\check-startup.ps1`, `.\scripts\remove-startup.ps1`

## Engineering Rules
- Keep all HTTP/network work off the Qt UI thread (`services/verifier.py`).
- Use injectable `Clock` (`core/clock.py`) for all scheduling and time-dependent logic; never mutate the Windows system clock for testing.
- Test mode (`--test-mode`) must use an isolated temporary database and unique single-instance socket name so it never pollutes production records.
- Never read browser cookies, saved passwords, session tokens, or browser profiles.
- Never bypass CAPTCHA, anti-bot protections, SmartScreen, Defender, or Windows security controls.
- Maintain emergency exit (normal termination, never marks daily goal completed, records an `emergency_exit` event).
- Follow TDD for core logic, run `ruff` and `pytest` before committing, and update `.planning/STATE.md` and `CHANGELOG.md` at completed milestones.
- Do not push to a remote repository without explicit user approval.
