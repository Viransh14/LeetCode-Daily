# LeetCode Daily

Native Windows 10/11 desktop reminder and automatic verifier for completing one accepted LeetCode problem every day at 22:00 IST (`Asia/Kolkata`).

## Current State
- Milestone 1 complete: workspace verified, Python 3.12 + PySide6 6.12.1 + PyInstaller 6.22.3 + pytest-qt stack ready, live LeetCode GraphQL `recentAcSubmissionList` verified for `ViranshJ14`.
- Stack: Python, PySide6, httpx, SQLite, Pydantic, zoneinfo/tzdata, platformdirs, PyInstaller, Windows Task Scheduler.
- Constraints: Completely free, no LLM/cloud backend/paid API, silent tray startup, persistent non-focus-stealing reminder with emergency exit.
