# 노래 음정 정밀 계산: NAS에서 아직 정밀 계산 안 한 녹음을 받아 계산하고 올림 (자세한 것은 pitch_hq.py 맨 위)
#   .\tools\pitch_hq\run.ps1            할 일 모두
#   .\tools\pitch_hq\run.ps1 --list     할 일만 보기
$ErrorActionPreference = 'Stop'
$Root = Split-Path (Split-Path $PSScriptRoot)
$Py = Join-Path $Root '.venv-pitch\Scripts\python.exe'
if (-not (Test-Path $Py)) { throw '먼저 .\tools\pitch_hq\setup.ps1을 실행해 주세요.' }
$env:PYTHONIOENCODING = 'utf-8'
$env:HF_HUB_DISABLE_SYMLINKS_WARNING = '1'
& $Py -W ignore (Join-Path $PSScriptRoot 'pitch_hq.py') @args
