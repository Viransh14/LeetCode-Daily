# INSTALLATION.md — LeetCode Daily

## Requirements
- Windows 10 or Windows 11 (64-bit)
- No Python installation required when using the packaged standalone executable.
- For building from source: Python 3.12+ with `.venv` dependencies from `requirements-dev.txt`.

## Build from Source
```powershell
.\scripts\build.ps1
```
Output location:
`dist\LeetCodeDaily\LeetCodeDaily.exe`

The package uses PyInstaller `--onedir --windowed` (no console window, fast startup, reliable Qt plugin discovery, lower false-positive risk than single-file self-extractors).

## Install (Per-User, No Admin Required)
```powershell
.\scripts\install.ps1
```
Optional flags:
- `-CreateDesktopShortcut` — Also creates a Desktop shortcut.
- `-SkipStartup` — Skips Windows Task Scheduler registration.
- `-NoLaunch` — Installs without immediately launching the app.
- `-InstallDir <path>` — Custom per-user install path (default: `%LOCALAPPDATA%\Programs\LeetCodeDaily`).

What the installer does:
1. Stops any running `LeetCodeDaily.exe` cleanly for upgrade.
2. Copies the standalone application to `%LOCALAPPDATA%\Programs\LeetCodeDaily\`.
3. Preserves existing settings and SQLite history in `%LOCALAPPDATA%\LeetCodeDaily\`.
4. Creates Start Menu shortcut (`LeetCode Daily.lnk`).
5. Registers per-user Task Scheduler task `LeetCodeDaily` (`AtLogOn`, Interactive, `RunLevel Limited`, battery-friendly, `MultipleInstances IgnoreNew`, launches with `--tray`).
6. Launches the app silently in the Windows system tray.

## Startup Task Management
```powershell
.\scripts\check-startup.ps1
.\scripts\install-startup.ps1
.\scripts\remove-startup.ps1
```
All three scripts are idempotent and never touch unrelated Task Scheduler tasks or startup entries.

## Testing the Reminder Immediately
Without changing your Windows clock:
```powershell
.\scripts\run-dev.ps1 -TestMode -FakeTime "2026-12-24T22:05:00+05:30"
```
Or, using the installed app, right-click the **LeetCode Daily** system tray icon → **Show Reminder**.
Test mode uses an isolated temp database (`%TEMP%\LeetCodeDaily_TestMode\`) and separate single-instance socket so it never contaminates your real records.

## Emergency Exit
1. Right-click the **LeetCode Daily** tray icon → **Emergency Exit**, **or** click **Emergency Exit** on the reminder popup / Settings dialog.
2. Confirm in the dialog.
3. The application shuts down cleanly, stops background workers, preserves all data, logs an `emergency_exit` event, and does **not** mark today completed or relaunch automatically during the same session.

## Uninstall
Preserve your settings and history:
```powershell
.\scripts\uninstall.ps1
```
Remove the app **and** delete local data in `%LOCALAPPDATA%\LeetCodeDaily\`:
```powershell
.\scripts\uninstall.ps1 -RemoveUserData
```

## Unsigned Executable Notice
Because this free local build is not code-signed with a paid Authenticode certificate, Windows SmartScreen may display an "Unknown publisher" warning on first run. Do **not** disable Windows Defender or SmartScreen; verify the executable was built directly from this repository before choosing to run it.
