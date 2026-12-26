# 내 PC에 로컬 AI 관리 프로그램을 설치 (다시 실행하면 새 agent.py로 바꾸고 키는 그대로 둠)
#
#   powershell -ExecutionPolicy Bypass -File pc_agent\install.ps1 -Nas <NAS의 집 안 주소>
#
# 하는 일 (관리자 승인이 필요해서 승인 창이 뜸):
# 1. agent.py와 tidy.py·assemble.py(3D 다듬기와 부품 조립, Blender가 깔려 있으면 씀), parts.py·skeleton.py·bones.py(3D 부품 나누기, 뼈대는 SkinTokens가 깔려 있으면 넣음), dots.py(도트), metal.py(다시 칠한 색에서 진짜 금속 가리기), box.py·blend.py(블렌더 맡기기: 가두는 상자와 그 안에서 도는 것), tools\mesh_fix(3D 고치기)를 LocalAI\agent로 복사하고 서명 키를 만듦 (config.json, 이 사용자와 관리자만 읽음).
#    이 저장소의 자리도 적어 둠: 노래 음정 정밀 분석은 저장소의 tools\pitch_hq와 .venv-pitch를 그대로 씀 (없으면 그 일만 하지 않음)
# 2. Windows가 켜질 때(로그인 전에도) 도는 예약 작업 \LocalAI\Agent 등록. 관리자 권한 없이 돎
# 3. 방화벽: NAS에서 오는 TCP 8799만 허용
# 4. AI가 저절로 켜지던 것을 끔: 예약 작업 ComfyUI·OpenWebUI 사용 안 함, 시작프로그램의 Ollama 바로가기는 LocalAI\backup으로 옮김
# 5. 자는 PC를 켜기 신호(매직 패킷)로만 깨우게 랜카드를 바꿈: 아무 접속에나 깨면 외출 모드에서 재워도 곧바로 다시 켜짐.
#    예전 값은 LocalAI\backup\lan.json에. 바꿀 때 랜카드가 다시 시작돼 원격 연결이 몇 초 끊김 (이미 바뀌어 있으면 건드리지 않음)
# 끝나면 pair.ps1로 NAS와 짝지음. 되돌리기: uninstall.ps1
param([Parameter(Mandatory)][ValidatePattern('^\d{1,3}(\.\d{1,3}){3}$')][string]$Nas,
      [string]$User = "$env:USERDOMAIN\$env:USERNAME", [string]$Root = "$env:USERPROFILE\LocalAI", [string]$Startup = [Environment]::GetFolderPath('Startup'))
$ErrorActionPreference = 'Stop'
$me = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $me.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $list = '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"", '-Nas', $Nas, '-User', "`"$User`"", '-Root', "`"$Root`"", '-Startup', "`"$Startup`""
    $p = Start-Process powershell.exe -Verb RunAs -ArgumentList $list -Wait -PassThru
    Get-Content "$Root\logs\install.log" -Encoding UTF8 -ErrorAction SilentlyContinue
    exit $p.ExitCode
}

$log = "$Root\logs\install.log"
New-Item -ItemType Directory -Force "$Root\logs", "$Root\agent", "$Root\backup" | Out-Null
Set-Content $log "$(Get-Date -Format 's') 설치 시작" -Encoding UTF8
function Write-Step($text) { Add-Content $log $text -Encoding UTF8; Write-Host $text }
try {
    $python = "$Root\python\cpython-3.12-windows-x86_64-none\python.exe"
    if (-not (Test-Path $python)) { throw "파이썬이 없음: $python" }
    $path = '\LocalAI\'
    if (Get-ScheduledTask -TaskPath $path -TaskName Agent -ErrorAction SilentlyContinue) {
        Stop-ScheduledTask -TaskPath $path -TaskName Agent
        Start-Sleep 2
    }
    if (Get-NetTCPConnection -LocalPort 8799 -State Listen -ErrorAction SilentlyContinue) { throw '8799 포트를 다른 프로그램이 쓰고 있음' }

    Copy-Item ('agent.py', 'tidy.py', 'assemble.py', 'parts.py', 'skeleton.py', 'bones.py', 'dots.py', 'metal.py', 'box.py', 'blend.py' | ForEach-Object { "$PSScriptRoot\$_" }) "$Root\agent" -Force
    New-Item -ItemType Directory -Force "$Root\agent\mesh_fix" | Out-Null
    Copy-Item ('fix.py', 'mesh_blender.py' | ForEach-Object { "$(Split-Path $PSScriptRoot)\tools\mesh_fix\$_" }) "$Root\agent\mesh_fix" -Force
    $file = "$Root\agent\config.json"
    $key = $null
    if (Test-Path $file) {
        $old = Get-Content $file -Raw -Encoding UTF8 | ConvertFrom-Json
        if (-not $old.listen -and $old.key.Length -ge 32) { $key = $old.key }      # listen은 시험용 설정에만 있음
    }
    if (-not $key) {
        $bytes = New-Object byte[] 32
        [Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
        $key = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_')
    }
    if (-not (Test-Path $file)) { New-Item -ItemType File $file | Out-Null }
    icacls $file /inheritance:r /grant:r "${User}:F" '*S-1-5-18:F' '*S-1-5-32-544:F' | Out-Null
    if ($LASTEXITCODE) { throw 'config.json 권한을 정하지 못함' }
    [IO.File]::WriteAllText($file, (@{ key = $key; port = 8799; allow = @($Nas); repo = (Split-Path $PSScriptRoot) } | ConvertTo-Json -Compress))
    Write-Step '1. 관리 프로그램을 복사하고 키를 준비함'

    $action = New-ScheduledTaskAction -Execute $python -Argument "-X utf8 `"$Root\agent\agent.py`"" -WorkingDirectory "$Root\agent"
    $principal = New-ScheduledTaskPrincipal -UserId $User -LogonType S4U -RunLevel Limited
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew `
        -RestartCount 99 -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero) -Priority 6
    Register-ScheduledTask -TaskPath $path -TaskName Agent -Action $action -Trigger (New-ScheduledTaskTrigger -AtStartup) -Principal $principal -Settings $settings `
        -Description '로컬 AI 관리 프로그램: 대시보드(NAS)가 AI와 PC 전원을 켜고 끔' -Force | Out-Null
    Write-Step '2. 예약 작업 \LocalAI\Agent를 등록함'

    Get-NetFirewallRule -DisplayName 'LocalAI Agent' -ErrorAction SilentlyContinue | Remove-NetFirewallRule
    # 프로그램 경로로는 좁히지 않음: 파이썬 폴더가 정션이라 방화벽이 보는 진짜 경로와 다르고, 파이썬을 올리면 또 바뀜
    New-NetFirewallRule -DisplayName 'LocalAI Agent' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8799 -RemoteAddress $Nas -Profile Private | Out-Null
    Write-Step "3. 방화벽: ${Nas}에서 오는 TCP 8799만 허용함"

    foreach ($name in 'ComfyUI', 'OpenWebUI') {
        if (Get-ScheduledTask -TaskPath $path -TaskName $name -ErrorAction SilentlyContinue) { Disable-ScheduledTask -TaskPath $path -TaskName $name | Out-Null }
    }
    if (Test-Path "$Startup\Ollama.lnk") { Move-Item "$Startup\Ollama.lnk" "$Root\backup\Ollama.lnk" -Force }
    Write-Step '4. AI 자동 실행을 끔'

    Start-ScheduledTask -TaskPath $path -TaskName Agent
    $until = (Get-Date).AddSeconds(20)
    while (-not (Get-NetTCPConnection -LocalPort 8799 -State Listen -ErrorAction SilentlyContinue)) {
        if ((Get-Date) -gt $until) { throw '관리 프로그램이 켜지지 않음 (LocalAI\logs\agent.log 확인)' }
        Start-Sleep -Milliseconds 500
    }
    Write-Step '관리 프로그램이 돌고 있음'

    # 맨 끝에: 원격 연결이 끊겨도 나머지는 이미 끝나 있게
    $lan = (Find-NetRoute -RemoteIPAddress $Nas | Where-Object { $_.InterfaceAlias } | Select-Object -First 1).InterfaceAlias
    $wake = @{}
    foreach ($word in '*WakeOnMagicPacket', '*WakeOnPattern') {
        $found = Get-NetAdapterAdvancedProperty -Name $lan -RegistryKeyword $word -ErrorAction SilentlyContinue
        if ($found) { $wake[$word] = [string]$found.RegistryValue[0] }
    }
    if ($wake['*WakeOnMagicPacket'] -ne '1') {
        Write-Step "5. 랜카드(${lan})의 켜기 신호가 꺼져 있거나 알 수 없어 그대로 둠: 장치 관리자에서 'Wake on Magic Packet'을 켠 뒤 다시 실행"
    } elseif ($wake['*WakeOnPattern'] -ne '1') {
        Write-Step "5. 랜카드(${lan})는 이미 켜기 신호로만 깨어남"
    } else {
        $before = @{ name = $lan; keyword = '*WakeOnPattern'; value = $wake['*WakeOnPattern'] } | ConvertTo-Json -Compress
        [IO.File]::WriteAllText("$Root\backup\lan.json", $before)
        Write-Step "5. 랜카드(${lan})가 켜기 신호로만 깨어나게 바꿈 (원격 연결이 몇 초 끊길 수 있음)"
        Set-NetAdapterAdvancedProperty -Name $lan -RegistryKeyword '*WakeOnPattern' -RegistryValue 0
    }
    Write-Step '완료'
} catch {
    Write-Step "실패: $_"
    exit 1
}
