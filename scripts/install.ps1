param(
    [string]$InstallDir = "",
    [switch]$CreateDesktopShortcut,
    [switch]$SkipStartup,
    [switch]$NoLaunch
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$SourceDir = Join-Path $RepoRoot "dist\LeetCodeDaily"
$SourceExe = Join-Path $SourceDir "LeetCodeDaily.exe"

if (-not (Test-Path $SourceExe)) {
    throw "Packaged executable not found at $SourceExe. Run scripts\build.ps1 first."
}

if ($InstallDir -eq "") {
    $InstallDir = Join-Path $env:LOCALAPPDATA "Programs\LeetCodeDaily"
}

Write-Host "Installing LeetCode Daily to: $InstallDir"

# Stop running copy cleanly if upgrading
$Running = Get-Process -Name "LeetCodeDaily" -ErrorAction SilentlyContinue
if ($null -ne $Running) {
    Write-Host "Stopping existing LeetCodeDaily process for upgrade..."
    $Running | Stop-Process -Force
    $deadline = (Get-Date).AddSeconds(6)
    while ((Get-Date) -lt $deadline) {
        if ($null -eq (Get-Process -Name "LeetCodeDaily" -ErrorAction SilentlyContinue)) {
            break
        }
        Start-Sleep -Milliseconds 250
    }
    Start-Sleep -Milliseconds 800
}

if (-not (Test-Path $InstallDir)) {
    New-Item -ItemType Directory -Path $InstallDir -Force | Out-Null
}

# Copy packaged binaries (user data lives separately in %LOCALAPPDATA%\LeetCodeDaily and is preserved)
Copy-Item -Path (Join-Path $SourceDir "*") -Destination $InstallDir -Recurse -Force

$InstalledExe = Join-Path $InstallDir "LeetCodeDaily.exe"
$WshShell = New-Object -ComObject WScript.Shell

# Start Menu shortcut
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$StartMenuShortcut = Join-Path $StartMenuDir "LeetCode Daily.lnk"
$Shortcut = $WshShell.CreateShortcut($StartMenuShortcut)
$Shortcut.TargetPath = $InstalledExe
$Shortcut.Arguments = "--dashboard"
$Shortcut.WorkingDirectory = $InstallDir
$Shortcut.Description = "LeetCode Daily - Daily coding reminder and verifier"
$Shortcut.IconLocation = "$InstalledExe,0"
$Shortcut.Save()
Write-Host "Created Start Menu shortcut: $StartMenuShortcut"

# Optional Desktop shortcut
if ($CreateDesktopShortcut) {
    $DesktopDir = [Environment]::GetFolderPath("Desktop")
    $DesktopShortcut = Join-Path $DesktopDir "LeetCode Daily.lnk"
    $DShortcut = $WshShell.CreateShortcut($DesktopShortcut)
    $DShortcut.TargetPath = $InstalledExe
    $DShortcut.Arguments = "--dashboard"
    $DShortcut.WorkingDirectory = $InstallDir
    $DShortcut.Description = "LeetCode Daily - Daily coding reminder and verifier"
    $DShortcut.IconLocation = "$InstalledExe,0"
    $DShortcut.Save()
    Write-Host "Created Desktop shortcut: $DesktopShortcut"
}

if (-not $SkipStartup) {
    & (Join-Path $PSScriptRoot "install-startup.ps1") -ExecutablePath $InstalledExe
}

if (-not $NoLaunch) {
    Write-Host "Launching LeetCode Daily in silent tray mode..."
    Start-Process -FilePath $InstalledExe -ArgumentList "--tray" -WorkingDirectory $InstallDir
}

Write-Host "Installation complete."
