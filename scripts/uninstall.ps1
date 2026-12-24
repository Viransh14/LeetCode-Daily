param(
    [string]$InstallDir = "",
    [string]$TaskName = "LeetCodeDaily",
    [switch]$RemoveUserData,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"

if ($InstallDir -eq "") {
    $InstallDir = Join-Path $env:LOCALAPPDATA "Programs\LeetCodeDaily"
}
$DataDir = Join-Path $env:LOCALAPPDATA "LeetCodeDaily"

if (-not $Yes) {
    $Prompt = "Uninstall LeetCode Daily from '$InstallDir'?"
    if ($RemoveUserData) {
        $Prompt += " WARNING: User data in '$DataDir' WILL BE DELETED."
    } else {
        $Prompt += " User data in '$DataDir' will be preserved."
    }
    $Answer = Read-Host "$Prompt (y/N)"
    if ($Answer -notin @("y", "Y", "yes", "YES")) {
        Write-Host "Uninstall cancelled."
        exit 0
    }
}

# Stop running app
$Running = Get-Process -Name "LeetCodeDaily" -ErrorAction SilentlyContinue
if ($null -ne $Running) {
    $Running | Stop-Process -Force
    Start-Sleep -Milliseconds 500
}

# Remove startup task
& (Join-Path $PSScriptRoot "remove-startup.ps1") -TaskName $TaskName

# Remove shortcuts created by LeetCode Daily
$StartMenuShortcut = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs\LeetCode Daily.lnk"
if (Test-Path $StartMenuShortcut) {
    Remove-Item -Path $StartMenuShortcut -Force
    Write-Host "Removed Start Menu shortcut."
}
$DesktopShortcut = Join-Path ([Environment]::GetFolderPath("Desktop")) "LeetCode Daily.lnk"
if (Test-Path $DesktopShortcut) {
    Remove-Item -Path $DesktopShortcut -Force
    Write-Host "Removed Desktop shortcut."
}

# Remove installed program directory (never touch unrelated directories)
if ((Test-Path $InstallDir) -and ($InstallDir -match "LeetCodeDaily$")) {
    Remove-Item -Path $InstallDir -Recurse -Force
    Write-Host "Removed install directory: $InstallDir"
}

if ($RemoveUserData) {
    if ((Test-Path $DataDir) -and ($DataDir -match "LeetCodeDaily$")) {
        Remove-Item -Path $DataDir -Recurse -Force
        Write-Host "Removed user data directory: $DataDir"
    }
} else {
    Write-Host "Preserved user data directory: $DataDir"
}

Write-Host "Uninstall complete."
