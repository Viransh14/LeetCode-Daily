"""Per-user Windows Task Scheduler integration helpers (no admin required)."""

from __future__ import annotations

import logging
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from leetcode_daily.config import TASK_SCHEDULER_NAME

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StartupStatus:
    registered: bool
    task_name: str
    state: str = "Not registered"
    action: str = ""
    detail: str = ""


def _ps_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def check_startup_status(task_name: str = TASK_SCHEDULER_NAME) -> StartupStatus:
    """Query Windows Task Scheduler for the per-user startup task status."""
    if sys.platform != "win32":
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Unsupported",
            detail="Task Scheduler is only available on Windows.",
        )

    ps_script = (
        f"$t = Get-ScheduledTask -TaskName {_ps_quote(task_name)} -ErrorAction SilentlyContinue; "
        "if ($null -eq $t) { Write-Output 'MISSING'; exit 0 }; "
        "$a = $t.Actions | Select-Object -First 1; "
        "Write-Output ('OK|' + $t.State + '|' + $a.Execute + ' ' + $a.Arguments)"
    )
    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=15,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:
        logger.warning("Failed to query startup task: %s", type(exc).__name__)
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Unknown",
            detail=f"Query failed: {type(exc).__name__}",
        )

    out = proc.stdout.strip()
    if out.startswith("OK|"):
        parts = out.split("|", 2)
        state = parts[1] if len(parts) > 1 else "Ready"
        action = parts[2] if len(parts) > 2 else ""
        return StartupStatus(
            registered=True,
            task_name=task_name,
            state=state,
            action=action,
        )
    if out == "MISSING":
        return StartupStatus(registered=False, task_name=task_name, state="Not registered")
    return StartupStatus(
        registered=False,
        task_name=task_name,
        state="Unknown",
        detail=(proc.stderr or out)[:200],
    )


def build_startup_command(exe_path: Path, *, tray_arg: str = "--tray") -> tuple[str, str]:
    """Return executable and arguments strings safely quoted for paths with spaces/Unicode."""
    resolved = str(Path(exe_path).resolve())
    return resolved, tray_arg


def register_startup_task(
    exe_path: Path,
    *,
    task_name: str = TASK_SCHEDULER_NAME,
    arguments: str = "--tray",
) -> StartupStatus:
    """Register or update the per-user login task without requiring admin privileges."""
    if sys.platform != "win32":
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Unsupported",
            detail="Task Scheduler is only available on Windows.",
        )

    resolved_exe, args = build_startup_command(exe_path, tray_arg=arguments)
    work_dir = str(Path(resolved_exe).parent)

    ps_script = "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$taskName = {_ps_quote(task_name)}",
            f"$exe = {_ps_quote(resolved_exe)}",
            f"$taskArgs = {_ps_quote(args)}",
            f"$workDir = {_ps_quote(work_dir)}",
            "$action = New-ScheduledTaskAction -Execute $exe "
            "-Argument $taskArgs -WorkingDirectory $workDir",
            "$userId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name",
            "$trigger = New-ScheduledTaskTrigger -AtLogOn -User $userId",
            "$principal = New-ScheduledTaskPrincipal -UserId $userId "
            "-LogonType Interactive -RunLevel Limited",
            "$settings = New-ScheduledTaskSettingsSet "
            "-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries "
            "-ExecutionTimeLimit ([TimeSpan]::Zero) "
            "-MultipleInstances IgnoreNew -StartWhenAvailable",
            "Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger "
            "-Principal $principal -Settings $settings -Force | Out-Null",
            "Write-Output 'REGISTERED'",
        ]
    )

    try:
        proc = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Error",
            detail=str(exc)[:200],
        )

    if proc.returncode != 0:
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Error",
            detail=(proc.stderr or proc.stdout).strip()[:300],
        )
    return check_startup_status(task_name)


def remove_startup_task(task_name: str = TASK_SCHEDULER_NAME) -> StartupStatus:
    """Idempotently remove the per-user startup task."""
    if sys.platform != "win32":
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Unsupported",
            detail="Task Scheduler is only available on Windows.",
        )

    ps_script = (
        f"$t = Get-ScheduledTask -TaskName {_ps_quote(task_name)} -ErrorAction SilentlyContinue; "
        "if ($null -ne $t) { "
        f"Unregister-ScheduledTask -TaskName {_ps_quote(task_name)} -Confirm:$false "
        "}; Write-Output 'REMOVED'"
    )
    try:
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", ps_script],
            capture_output=True,
            text=True,
            timeout=20,
            check=False,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except Exception as exc:
        return StartupStatus(
            registered=False,
            task_name=task_name,
            state="Error",
            detail=str(exc)[:200],
        )
    return check_startup_status(task_name)
