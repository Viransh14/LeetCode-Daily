param(
    [string]$ExecutablePath = "",
    [string]$TaskName = "LeetCodeDaily",
    [string]$Arguments = "--tray"
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")

if ($ExecutablePath -eq "") {
    $InstalledExe = Join-Path $env:LOCALAPPDATA "Programs\LeetCodeDaily\LeetCodeDaily.exe"
    $DistExe = Join-Path $RepoRoot "dist\LeetCodeDaily\LeetCodeDaily.exe"
    if (Test-Path $InstalledExe) {
        $ExecutablePath = $InstalledExe
    } elseif (Test-Path $DistExe) {
        $ExecutablePath = $DistExe
    } else {
        throw "No LeetCodeDaily.exe found. Provide -ExecutablePath or build/install first."
    }
}

$ResolvedExe = (Resolve-Path $ExecutablePath).Path
$WorkingDir = Split-Path -Parent $ResolvedExe
$UserId = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name

$Action = New-ScheduledTaskAction -Execute $ResolvedExe -Argument $Arguments -WorkingDirectory $WorkingDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $UserId
$Principal = New-ScheduledTaskPrincipal -UserId $UserId -LogonType Interactive -RunLevel Limited
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -MultipleInstances IgnoreNew `
    -StartWhenAvailable

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Principal $Principal `
    -Settings $Settings `
    -Description "Starts LeetCode Daily silently in the system tray at user login." `
    -Force | Out-Null

Write-Host "Startup task '$TaskName' registered for '$UserId' -> `"$ResolvedExe`" $Arguments"
