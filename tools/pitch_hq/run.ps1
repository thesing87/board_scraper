# 노래 음정 정밀 계산: NAS에서 아직 정밀 계산 안 한 녹음을 받아 계산하고 올림 (자세한 것은 pitch_hq.py 맨 위)
#   .\tools\pitch_hq\run.ps1            할 일 모두
#   .\tools\pitch_hq\run.ps1 --list     할 일만 보기
$ErrorActionPreference = 'Stop'
$Root = Split-Path (Split-Path $PSScriptRoot)
$Py = Join-Path $Root '.venv-pitch\Scripts\python.exe'
if (-not (Test-Path $Py)) { throw '먼저 .\tools\pitch_hq\setup.ps1을 실행해 주세요.' }
$env:PYTHONIOENCODING = 'utf-8'
[Console]::OutputEncoding = [Text.Encoding]::UTF8   # 파이썬이 쓰는 UTF-8을 그대로 읽게 (로그 파일 한글이 깨지지 않게)
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
$env:HF_HUB_VERBOSITY = 'error'
# 출력을 파일로 돌리면 PowerShell 5.1이 파이썬의 stderr(경고·진행 막대)를 오류로 바꿔 'Stop'에서 멈추므로 여기부터는 Continue
$ErrorActionPreference = 'Continue'
& $Py -W ignore (Join-Path $PSScriptRoot 'pitch_hq.py') @args
exit $LASTEXITCODE
