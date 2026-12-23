# Run a command in the logged-on user's desktop session (an interactive one-off scheduled task) and wait for it.
param([Parameter(Mandatory)] [string] $Exe, [string] $Args = '', [int] $TimeoutSec = 600)
$name = 'toe-app-' + [guid]::NewGuid().ToString('N').Substring(0, 8)
$action = if ($Args) { New-ScheduledTaskAction -Execute $Exe -Argument $Args } else { New-ScheduledTaskAction -Execute $Exe }
$principal = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit (New-TimeSpan -Seconds ($TimeoutSec + 60)) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
Register-ScheduledTask -TaskName $name -Action $action -Principal $principal -Settings $settings | Out-Null
Start-ScheduledTask -TaskName $name
$deadline = (Get-Date).AddSeconds($TimeoutSec)
Start-Sleep -Seconds 3
while ((Get-ScheduledTask -TaskName $name).State -eq 'Running' -and (Get-Date) -lt $deadline) { Start-Sleep -Seconds 3 }
$info = Get-ScheduledTaskInfo -TaskName $name
"task $name state=" + (Get-ScheduledTask -TaskName $name).State + " lastResult=" + $info.LastTaskResult
Unregister-ScheduledTask -TaskName $name -Confirm:$false
