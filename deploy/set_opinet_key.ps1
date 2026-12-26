# 주유비(/fuel/)의 오피넷 인증키를 NAS의 .env에 넣고 웹서버를 다시 시작함. 키를 바꿀 때도 다시 돌리면 됨
#
#   .\deploy\set_opinet_key.ps1            키를 복사해 두고 Enter만 눌러도 됨
#   .\deploy\set_opinet_key.ps1 -DryRun    키가 맞는지와 NAS 연결만 확인 (아무것도 바꾸지 않음)
#
# 키는 화면·명령 기록·파일(NAS의 .env 말고)에 남기지 않음. 오피넷에 한 번 물어 확인한 뒤 ssh의 표준 입력으로만 NAS에 보냄.
# 키 신청: https://www.opinet.co.kr/user/custapi/openApiNew.do
param([switch]$DryRun, [string]$NasDir = '/volume2/docker/fmkorea-scraper')

$ErrorActionPreference = 'Stop'

function Stop-Setup([string]$Message) {
    Write-Host "[멈춤] $Message" -ForegroundColor Red
    exit 1
}

function Read-Key {
    Write-Host '오피넷 인증키를 붙여 넣고 Enter를 누르세요 (글자는 *로만 보임).'
    Write-Host '키를 복사해 두었다면 그냥 Enter만 눌러도 됩니다.'
    $secure = Read-Host '인증키' -AsSecureString
    $text = (New-Object Net.NetworkCredential '', $secure).Password
    # 창에 따라 Ctrl+V가 붙여 넣기 대신 글자 하나로 들어옴 → 그때도 복사해 둔 것을 씀
    $text = $text -replace '[\s\x00-\x1f]', ''
    if (-not $text) {
        $text = "$(Get-Clipboard -Raw)" -replace '[\s\x00-\x1f]', ''
        Write-Host '복사해 둔 것을 씁니다.'
    }
    return $text
}

# 오피넷은 키가 틀려도 오류 대신 빈 목록을 줌. 맞으면 $true, 빈 목록이면 $false, 연결이 안 되면 $null
function Test-OpinetKey([string]$Key) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    try {
        $r = Invoke-RestMethod -Uri "https://www.opinet.co.kr/api/areaCode.do?out=json&certkey=$([uri]::EscapeDataString($Key))" -TimeoutSec 20
        if ($r -is [string]) { $r = $r | ConvertFrom-Json }
        return @($r.RESULT.OIL | Where-Object { $_ }).Count -gt 0
    } catch {
        return $null        # 오류 글에 키가 든 주소가 있을 수 있어 보이지 않음
    }
}

# ssh에 글을 표준 입력으로 보내고 (마지막 줄, 오류 글)을 받음.
# PowerShell의 파이프는 줄끝을 바꾸고 맨 앞에 표시(BOM)를 붙일 수 있어 바이트로 직접 보내고, 첫 줄은 버리게 함
function Invoke-Nas([string]$Alias, [string]$Script) {
    $info = New-Object Diagnostics.ProcessStartInfo 'ssh', "-o BatchMode=yes -o ConnectTimeout=6 $Alias `"tail -n +2 | sh`""
    $info.UseShellExecute = $false
    $info.RedirectStandardInput = $info.RedirectStandardOutput = $info.RedirectStandardError = $true
    $p = [Diagnostics.Process]::Start($info)
    $out, $err = $p.StandardOutput.ReadToEndAsync(), $p.StandardError.ReadToEndAsync()
    try {
        $bytes = [Text.Encoding]::UTF8.GetBytes("`n" + ($Script -replace "`r", '') + "`n")
        $p.StandardInput.BaseStream.Write($bytes, 0, $bytes.Length)
        $p.StandardInput.Close()
    } catch [IO.IOException] { }       # 연결이 안 되면 먼저 닫힘
    $p.WaitForExit()
    return @{ Last = "$(@($out.Result -split "`n" | Where-Object { $_.Trim() })[-1])".Trim(); Error = $err.Result }
}

$key = Read-Key
if ($key -notmatch '^[A-Za-z0-9._=+/-]{6,100}$') {
    Stop-Setup "인증키로 보이지 않아요 ($($key.Length)글자). 키만 복사했는지 확인하고 다시 실행해 주세요. 바뀐 것은 없습니다."
}
Write-Host "[1/3] 오피넷에 키를 확인하는 중 ($($key.Length)글자)..."
$good = Test-OpinetKey $key
if ($good) {
    Write-Host '      맞는 키입니다.' -ForegroundColor Green
} else {
    if ($null -eq $good) { Write-Host '      오피넷에 연결하지 못해 확인하지 못했어요.' -ForegroundColor Yellow }
    else { Write-Host '      오피넷이 빈 답을 줬어요. 키가 틀렸거나, 방금 신청해 아직 켜지지 않았을 수 있어요.' -ForegroundColor Yellow }
    if ((Read-Host '      그래도 넣을까요? (y/N)') -notmatch '^\s*[yY]') { Stop-Setup '넣지 않았습니다. 바뀐 것은 없습니다.' }
}

Write-Host '[2/3] NAS에 연결하는 중...'
$nas = 'nas', 'nas-ext' | Where-Object { (Invoke-Nas $_ 'echo READY').Last -eq 'READY' } | Select-Object -First 1
if (-not $nas) { Stop-Setup 'NAS에 연결하지 못했어요 (ssh nas, nas-ext). 바뀐 것은 없습니다.' }
Write-Host "      연결됨 ($nas)" -ForegroundColor Green
if ($DryRun) { Write-Host '[끝] 확인만 했습니다. 바뀐 것은 없습니다.'; exit 0 }

Write-Host '[3/3] 키를 넣고 웹서버를 다시 시작하는 중 (1분쯤, 자동 배포 중이면 끝날 때까지 기다림)...'
$body = [IO.File]::ReadAllText((Join-Path $PSScriptRoot 'set_opinet_key.sh'))
$r = Invoke-Nas $nas "KEY='$key'`nDIR='$NasDir'`n$body"
switch ($r.Last) {
    'OK'           { Write-Host '[끝] 키를 넣었고 웹서버가 읽었습니다. 잠시 뒤 주유비 화면을 새로 열어 보세요.' -ForegroundColor Green; exit 0 }
    'SAVED_ONLY'   { $why = '키는 넣었지만 웹서버를 다시 시작하지 못했어요. .\deploy\deploy.ps1 -Restart를 실행해 주세요.' }
    'NOT_LOADED'   { $why = '키는 넣었지만 웹서버가 읽었는지 확인하지 못했어요. 주유비 화면이 그대로면 .\deploy\deploy.ps1 -Restart를 실행해 주세요.' }
    'BUSY'         { $why = 'NAS가 배포하는 중이라 넣지 않았어요. 몇 분 뒤 다시 실행해 주세요. 바뀐 것은 없습니다.' }
    'NO_ENV'       { $why = "NAS의 $NasDir/.env를 찾지 못했거나 고칠 수 없어요. 바뀐 것은 없습니다." }
    'NO_TMP'       { $why = 'NAS에 임시 파일을 만들지 못했어요. 바뀐 것은 없습니다.' }
    'WRITE_FAILED' { $why = 'NAS의 .env에 쓰지 못해 원래대로 되돌렸어요.' }
    default        { $why = '작업 도중 NAS와 연결이 끊겼을 수 있어요. 다시 실행해 주세요 (여러 번 해도 괜찮음).' }
}
# 오류 글에 키가 섞여 있으면 가림
$detail = @($r.Error -split "`n" | Where-Object { $_.Trim() -and $_ -notmatch '^\*\* ' } | Select-Object -Last 4) -join "`n"
if ($detail) { Write-Host $detail.Replace($key, '(키)') }
Stop-Setup $why
