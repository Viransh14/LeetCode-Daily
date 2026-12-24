param(
    [switch]$Clean
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$PyInstallerExe = Join-Path $RepoRoot ".venv\Scripts\pyinstaller.exe"
$SpecFile = Join-Path $RepoRoot "leetcode_daily.spec"

if (-not (Test-Path $PyInstallerExe)) {
    throw "PyInstaller not found at: $PyInstallerExe"
}

Push-Location $RepoRoot
try {
    # Ensure icons exist
    $IconPath = Join-Path $RepoRoot "src\leetcode_daily\assets\icon.ico"
    if (-not (Test-Path $IconPath)) {
        $env:PYTHONPATH = Join-Path $RepoRoot "src"
        $env:QT_QPA_PLATFORM = "offscreen"
        & $PythonExe -m leetcode_daily --generate-icons (Join-Path $RepoRoot "src\leetcode_daily\assets")
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    $ArgsList = @("--noconfirm")
    if ($Clean) { $ArgsList += "--clean" }
    $ArgsList += $SpecFile

    Write-Host "Building LeetCode Daily standalone package..."
    & $PyInstallerExe @ArgsList
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $BuiltExe = Join-Path $RepoRoot "dist\LeetCodeDaily\LeetCodeDaily.exe"
    if (-not (Test-Path $BuiltExe)) {
        throw "Build completed but executable not found at: $BuiltExe"
    }
    Write-Host "Build succeeded: $BuiltExe"
} finally {
    Pop-Location
}
