# install.ps1이 한 일을 되돌림: 관리 프로그램을 멈추고 지우고, AI가 로그인할 때 저절로 켜지던 예전 상태로.
# 외출 모드를 켜 둔 채면 Windows의 절전 시간도, 랜카드의 깨우기 설정도 예전 값으로 (랜카드가 다시 시작돼 원격 연결이 몇 초 끊김)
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
if (Test-Path "$Root\agent\away.json") {
    $away = Get-Content "$Root\agent\away.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    if ($away.on) {
        powercfg /setacvalueindex $away.before.scheme SUB_SLEEP STANDBYIDLE $away.before.seconds
        if ($LASTEXITCODE) { throw '절전 시간을 되돌리지 못함 (Windows 설정의 전원에서 직접 바꿔 주세요)' }
        powercfg /setactive SCHEME_CURRENT
    }
    Remove-Item "$Root\agent\away.json"
}
Get-NetFirewallRule -DisplayName 'LocalAI Agent' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($name in 'ComfyUI', 'OpenWebUI') {
    if (Get-ScheduledTask -TaskPath $path -TaskName $name -ErrorAction SilentlyContinue) { Enable-ScheduledTask -TaskPath $path -TaskName $name | Out-Null }
}
if (Test-Path "$Root\backup\Ollama.lnk") { Move-Item "$Root\backup\Ollama.lnk" "$Startup\Ollama.lnk" -Force }
Remove-Item "$Root\agent\config.json" -ErrorAction SilentlyContinue
if (Test-Path "$Root\backup\lan.json") {
    $lan = Get-Content "$Root\backup\lan.json" -Raw -Encoding UTF8 | ConvertFrom-Json
    Set-NetAdapterAdvancedProperty -Name $lan.name -RegistryKeyword $lan.keyword -RegistryValue $lan.value
    Remove-Item "$Root\backup\lan.json"
}
