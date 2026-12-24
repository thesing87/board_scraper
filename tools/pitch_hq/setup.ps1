# 노래 음정 정밀 계산(tools/pitch_hq) 준비 — 이 PC에서 처음 한 번
#   .venv-pitch 가상환경 (Python 3.14) + PyTorch(GPU, CUDA 12.8) + Demucs·onnxruntime·librosa·FCPE
#   음 찾기 RMVPE(약 361MB)와 목소리 분리 kim(약 913MB, MIT)을 Hugging Face에서 받아 tools/pitch_hq/models/에 (sha256 확인)
#   이미 받은 것이 있고 판만 올랐을 때도 다시 실행하면 빠진 것만 채움
#   Demucs 모델(htdemucs_ft)은 처음 계산할 때 저절로 받음
# 필요: py(Python 3.14), ffmpeg(PATH), ssh 별칭 nas (~/.ssh/config)
$ErrorActionPreference = 'Stop'
$Root = Split-Path (Split-Path $PSScriptRoot)
$Venv = Join-Path $Root '.venv-pitch'
$Py = Join-Path $Venv 'Scripts\python.exe'
$Models = @(
    @{ File = 'rmvpe.onnx'; Url = 'https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/rmvpe.onnx'
       Sha = '5370e71ac80af8b4b7c793d27efd51fd8bf962de3a7ede0766dac0befa3660fd' },
    @{ File = 'kim.ckpt'; Url = 'https://huggingface.co/KimberleyJSN/melbandroformer/resolve/main/MelBandRoformer.ckpt'
       Sha = '87201f4d31afb5bc79993230fc49446918425574db48c01c405e44f365c7559e' }
)

if (-not (Test-Path $Py)) {
    Write-Host '[1/3] 가상환경 만들기'
    py -3.14 -m venv $Venv
    & $Py -m pip install --upgrade pip -q
}
Write-Host '[2/3] PyTorch(GPU)와 라이브러리 설치'
& $Py -m pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cu128
& $Py -m pip install -q -r (Join-Path $PSScriptRoot 'requirements.txt')

Write-Host '[3/3] 모델 (RMVPE · kim)'
New-Item -ItemType Directory -Force (Join-Path $PSScriptRoot 'models') | Out-Null
$ProgressPreference = 'SilentlyContinue'   # PowerShell 5.1은 진행 막대를 그리느라 큰 파일을 아주 느리게 받음
foreach ($m in $Models) {
    $File = Join-Path $PSScriptRoot "models\$($m.File)"
    if ((Test-Path $File) -and (Get-FileHash $File -Algorithm SHA256).Hash.ToLower() -eq $m.Sha) { continue }
    Write-Host "  받는 중: $($m.File)"
    Invoke-WebRequest $m.Url -OutFile "$File.part" -UseBasicParsing
    if ((Get-FileHash "$File.part" -Algorithm SHA256).Hash.ToLower() -ne $m.Sha) {
        Remove-Item "$File.part"
        throw "모델 파일이 예상과 달라요 (sha256): $($m.File)"
    }
    Move-Item -Force "$File.part" $File
}
& $Py -c "import torch; print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '없음 (CPU로 계산, 느림)')"
Write-Host '준비 끝. 계산: .\tools\pitch_hq\run.ps1'
