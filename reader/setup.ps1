# Recreates the local environments under $env:USERPROFILE\.strudy (outside OneDrive).
# Needs: uv (https://docs.astral.sh/uv/), git, an NVIDIA GPU with a recent driver.
$ErrorActionPreference = "Stop"
$H = if ($env:STRUDY_HOME) { $env:STRUDY_HOME } else { Join-Path $env:USERPROFILE ".strudy" }
New-Item -ItemType Directory -Force $H | Out-Null
Set-Location $H
$env:UV_LOCK_TIMEOUT = "3600"
$cu = "https://download.pytorch.org/whl/cu126"
$torch = @("torch==2.14.1+cu126", "torchaudio==2.11.0+cu126", "--index-url", $cu,
           "--extra-index-url", "https://pypi.org/simple", "--index-strategy", "unsafe-best-match")

# Main pipeline: PDF, alignment, assembly, video
uv venv --python 3.12 main
uv pip install --python main\Scripts\python.exe @torch pypdfium2 numpy soundfile pillow transformers inflect pip-licenses av

# Ming-3.0-tts 0.5B (MIT): pins torch 2.6 / transformers 4.46.3
if (-not (Test-Path ming-repo)) { git clone --depth 1 https://github.com/inclusionAI/Ming-3.0-tts.git ming-repo }
uv venv --python 3.12 ming
uv pip install --python ming\Scripts\python.exe torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
uv pip install --python ming\Scripts\python.exe -r ming-repo\requirements.txt

# VoxCPM2 (Apache-2.0)
uv venv --python 3.12 voxcpm
uv pip install --python voxcpm\Scripts\python.exe voxcpm @torch

# Kokoro-82M (Apache-2.0)
uv venv --python 3.12 kokoro
uv pip install --python kokoro\Scripts\python.exe "kokoro>=0.9.4" "misaki[en]" soundfile @torch `
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"

# ffmpeg
if (-not (Get-Command ffmpeg -ErrorAction SilentlyContinue)) { winget install --id Gyan.FFmpeg -e }
Write-Host "Kurulum tamam: $H"
