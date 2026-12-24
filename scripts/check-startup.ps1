param(
    [string]$TaskName = "LeetCodeDaily"
)

$ErrorActionPreference = "Stop"
$Task = Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
if ($null -eq $Task) {
    Write-Output "Status: Not registered ($TaskName)"
    exit 0
}

$Action = $Task.Actions | Select-Object -First 1
$Principal = $Task.Principal
Write-Output "Task Name : $($Task.TaskName)"
Write-Output "State     : $($Task.State)"
Write-Output "User      : $($Principal.UserId)"
Write-Output "RunLevel  : $($Principal.RunLevel)"
Write-Output "Execute   : $($Action.Execute)"
Write-Output "Arguments : $($Action.Arguments)"
Write-Output "WorkDir   : $($Action.WorkingDirectory)"
