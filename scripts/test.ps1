param(
    [switch]$Live,
    [switch]$Coverage
)

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
$PythonExe = Join-Path $RepoRoot ".venv\Scripts\python.exe"
$RuffExe = Join-Path $RepoRoot ".venv\Scripts\ruff.exe"

if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment Python not found at: $PythonExe"
}

$env:QT_QPA_PLATFORM = "offscreen"
Push-Location $RepoRoot
try {
    if (Test-Path $RuffExe) {
        Write-Host "Running Ruff lint check..."
        & $RuffExe check src tests
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }

    $PytestArgs = @("-m", "pytest", "-v")
    if ($Live) {
        $PytestArgs += "-m"
        $PytestArgs += "live"
    } else {
        $PytestArgs += "-m"
        $PytestArgs += "not live"
    }
    if ($Coverage) {
        $PytestArgs += "--cov=leetcode_daily"
        $PytestArgs += "--cov-report=term-missing"
    }

    Write-Host "Running pytest..."
    & $PythonExe @PytestArgs
    exit $LASTEXITCODE
} finally {
    Pop-Location
}
