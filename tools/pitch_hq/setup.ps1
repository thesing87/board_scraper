# 노래 음정 정밀 계산(tools/pitch_hq) 준비 — 이 PC에서 처음 한 번
#   .venv-pitch 가상환경 (Python 3.14) + PyTorch(GPU, CUDA 12.8) + Demucs·onnxruntime·librosa
#   RMVPE 모델(약 361MB)을 Hugging Face의 RVC 공식 저장소에서 받아 tools/pitch_hq/models/에 (sha256 확인)
#   Demucs 모델(htdemucs_ft)은 처음 계산할 때 저절로 받음
# 필요: py(Python 3.14), ffmpeg(PATH), ssh 별칭 nas (~/.ssh/config)
$ErrorActionPreference = 'Stop'
$Root = Split-Path (Split-Path $PSScriptRoot)
$Venv = Join-Path $Root '.venv-pitch'
$Py = Join-Path $Venv 'Scripts\python.exe'
$Model = Join-Path $PSScriptRoot 'models\rmvpe.onnx'
$ModelUrl = 'https://huggingface.co/lj1995/VoiceConversionWebUI/resolve/main/rmvpe.onnx'
$ModelSha = '5370e71ac80af8b4b7c793d27efd51fd8bf962de3a7ede0766dac0befa3660fd'

if (-not (Test-Path $Py)) {
    Write-Host '[1/3] 가상환경 만들기'
    py -3.14 -m venv $Venv
    & $Py -m pip install --upgrade pip -q
}
Write-Host '[2/3] PyTorch(GPU)와 라이브러리 설치'
& $Py -m pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cu128
& $Py -m pip install -q -r (Join-Path $PSScriptRoot 'requirements.txt')

Write-Host '[3/3] RMVPE 모델'
if (-not (Test-Path $Model) -or (Get-FileHash $Model -Algorithm SHA256).Hash.ToLower() -ne $ModelSha) {
    New-Item -ItemType Directory -Force (Split-Path $Model) | Out-Null
    Invoke-WebRequest $ModelUrl -OutFile "$Model.part"
    if ((Get-FileHash "$Model.part" -Algorithm SHA256).Hash.ToLower() -ne $ModelSha) {
        Remove-Item "$Model.part"
        throw 'RMVPE 모델 파일이 예상과 달라요 (sha256)'
    }
    Move-Item -Force "$Model.part" $Model
}
& $Py -c "import torch; print('GPU:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else '없음 (CPU로 계산, 느림)')"
Write-Host '준비 끝. 계산: .\tools\pitch_hq\run.ps1'
