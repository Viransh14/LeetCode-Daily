param(
    [switch]$Dashboard,
    [switch]$ShowReminder,
    [switch]$TestMode,
    [string]$FakeTime = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment Python not found at: $PythonExe"
}

$env:PYTHONPATH = Join-Path $RepoRoot "src"
$ArgsList = @("-m", "leetcode_daily")

if ($Dashboard) { $ArgsList += "--dashboard" }
if ($ShowReminder) { $ArgsList += "--show-reminder" }
if ($TestMode) { $ArgsList += "--test-mode" }
if ($FakeTime -ne "") {
    $ArgsList += "--fake-time"
    $ArgsList += $FakeTime
}

if (-not $Dashboard -and -not $ShowReminder) {
    $ArgsList += "--tray"
}

& $PythonExe @ArgsList
exit $LASTEXITCODE
