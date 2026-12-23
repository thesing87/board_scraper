# install.ps1이 한 일을 되돌림: 관리 프로그램을 멈추고 지우고, AI가 로그인할 때 저절로 켜지던 예전 상태로
#
#   powershell -ExecutionPolicy Bypass -File pc_agent\uninstall.ps1
param([string]$Root = "$env:USERPROFILE\LocalAI", [string]$Startup = [Environment]::GetFolderPath('Startup'))
$ErrorActionPreference = 'Stop'
$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $p = Start-Process powershell.exe -Verb RunAs -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Root', "`"$Root`"", '-Startup', "`"$Startup`"" -Wait -PassThru
    exit $p.ExitCode
}
$path = '\LocalAI\'
if (Get-ScheduledTask -TaskPath $path -TaskName Agent -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskPath $path -TaskName Agent
    Unregister-ScheduledTask -TaskPath $path -TaskName Agent -Confirm:$false
}
Get-NetFirewallRule -DisplayName 'LocalAI Agent' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($name in 'ComfyUI', 'OpenWebUI') {
    if (Get-ScheduledTask -TaskPath $path -TaskName $name -ErrorAction SilentlyContinue) { Enable-ScheduledTask -TaskPath $path -TaskName $name | Out-Null }
}
if (Test-Path "$Root\backup\Ollama.lnk") { Move-Item "$Root\backup\Ollama.lnk" "$Startup\Ollama.lnk" -Force }
Remove-Item "$Root\agent\config.json" -ErrorAction SilentlyContinue
