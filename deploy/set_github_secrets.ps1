# YeYe홈 앱 자동 빌드(.github/workflows/android-apk.yml)에 쓰는 GitHub 저장소 비밀값 5개를 이 PC의 파일에서 읽어 넣음.
# 비밀값은 화면에 찍지 않고 gh에 표준 입력으로만 넘김. 서명 키나 암호를 바꾸면 다시 돌리면 됨(같은 이름이면 덮어씀).
#
#   powershell -ExecutionPolicy Bypass -File deploy\set_github_secrets.ps1 -DryRun   # 읽을 수 있는지만 확인 (아무것도 안 올림)
#   powershell -ExecutionPolicy Bypass -File deploy\set_github_secrets.ps1           # 실제로 넣기
#
# 필요한 것: gh 로그인(gh auth login, 저장소 관리 권한), android/ledger-notify/keystore.properties,
#           그 안의 storeFile이 가리키는 .jks, android/ledger-notify/app/google-services.json
param(
    [switch]$DryRun,
    [string]$Repo = 'thesing87/board_scraper'
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$appDir = Join-Path $root 'android\ledger-notify'
$propsPath = Join-Path $appDir 'keystore.properties'
$gsPath = Join-Path $appDir 'app\google-services.json'

function Stop-Setup([string]$msg) {
    Write-Host "[멈춤] $msg" -ForegroundColor Red
    exit 1
}

# keystore.properties를 java.util.Properties처럼 읽음 (\: \= \\ \uXXXX 같은 이스케이프 풀기)
function Read-Props([string]$path) {
    $map = @{}
    foreach ($line in [IO.File]::ReadAllLines($path)) {
        $t = $line.TrimStart()
        if ($t -eq '' -or $t.StartsWith('#') -or $t.StartsWith('!')) { continue }
        $m = [regex]::Match($t, '^((?:\\.|[^=:\s\\])+)\s*[=:\s]\s*(.*)$')
        if (-not $m.Success) { continue }
        $unescape = {
            param($s)
            [regex]::Replace($s, '\\(u[0-9a-fA-F]{4}|.)', {
                param($x)
                $c = $x.Groups[1].Value
                if ($c.Length -eq 5) { return [string][char][Convert]::ToInt32($c.Substring(1), 16) }
                switch ($c) { 't' { "`t" } 'n' { "`n" } 'r' { "`r" } 'f' { "`f" } default { $c } }
            })
        }
        $map[(& $unescape $m.Groups[1].Value)] = (& $unescape $m.Groups[2].Value)
    }
    return $map
}

if (-not (Test-Path $propsPath)) { Stop-Setup "keystore.properties가 없어요: $propsPath" }
if (-not (Test-Path $gsPath)) { Stop-Setup "google-services.json이 없어요: $gsPath" }

$props = Read-Props $propsPath
foreach ($k in 'storeFile', 'storePassword', 'keyAlias', 'keyPassword') {
    if (-not $props[$k]) { Stop-Setup "keystore.properties에 $k 값이 없어요" }
}
$jks = $props['storeFile']
if (-not [IO.Path]::IsPathRooted($jks)) { $jks = Join-Path (Join-Path $appDir 'app') $jks }
if (-not (Test-Path $jks)) { Stop-Setup "서명 키 파일이 없어요: $jks" }

$gsText = [IO.File]::ReadAllText($gsPath)
try { $null = $gsText | ConvertFrom-Json } catch { Stop-Setup 'google-services.json이 올바른 JSON이 아니에요' }

$secrets = [ordered]@{
    YEYE_KEYSTORE_BASE64      = [Convert]::ToBase64String([IO.File]::ReadAllBytes($jks))
    YEYE_STORE_PASSWORD       = $props['storePassword']
    YEYE_KEY_ALIAS            = $props['keyAlias']
    YEYE_KEY_PASSWORD         = $props['keyPassword']
    YEYE_GOOGLE_SERVICES_JSON = $gsText
}

Write-Host "저장소: $Repo"
Write-Host "서명 키: $jks"
foreach ($name in $secrets.Keys) { Write-Host ("  {0,-26} {1}자" -f $name, $secrets[$name].Length) }

if ($DryRun) {
    Write-Host '점검만 했어요 (-DryRun). 아무것도 올리지 않았어요.' -ForegroundColor Yellow
    exit 0
}

if (-not (Get-Command gh -ErrorAction SilentlyContinue)) { Stop-Setup 'gh(GitHub CLI)가 없어요: winget install GitHub.cli' }
gh auth status *> $null
if ($LASTEXITCODE -ne 0) { Stop-Setup 'gh에 로그인되어 있지 않아요: gh auth login' }

# 한글 등이 ?로 바뀌지 않게 표준 입력을 UTF-8(BOM 없음)로 보냄. gh는 끝의 줄바꿈을 떼고 저장함.
$OutputEncoding = New-Object System.Text.UTF8Encoding $false
foreach ($name in $secrets.Keys) {
    $secrets[$name] | gh secret set $name --repo $Repo
    if ($LASTEXITCODE -ne 0) { Stop-Setup "$name 을(를) 넣지 못했어요" }
    Write-Host "  넣음: $name" -ForegroundColor Green
}

Write-Host ''
Write-Host '끝. 확인: gh secret list --repo' $Repo
Write-Host '빌드 다시 돌리기: gh workflow run android-apk.yml --repo' $Repo
