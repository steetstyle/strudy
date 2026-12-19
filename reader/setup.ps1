# Recreates the local environments under $env:USERPROFILE\.strudy (outside OneDrive).
# Needs: uv (https://docs.astral.sh/uv/), git, an NVIDIA GPU with a recent driver.
# Kurulu ortamlar atlanır. Bir ortamı yeniden kurmak için klasörünü sil ve tekrar çalıştır.
# Genellikle doğrudan değil, proje kökündeki Strudy.cmd üzerinden çalışır.
param([string[]]$Only)
$ErrorActionPreference = "Stop"
$H = if ($env:STRUDY_HOME) { $env:STRUDY_HOME } else { Join-Path $env:USERPROFILE ".strudy" }
New-Item -ItemType Directory -Force $H | Out-Null
Set-Location $H
$env:UV_LOCK_TIMEOUT = "3600"
$cu = "https://download.pytorch.org/whl/cu126"
$torch = @("torch==2.14.1+cu126", "torchaudio==2.11.0+cu126", "--index-url", $cu,
           "--extra-index-url", "https://pypi.org/simple", "--index-strategy", "unsafe-best-match")

function Invoke-Checked { & $args[0] @($args | Select-Object -Skip 1); if ($LASTEXITCODE) { throw "Komut başarısız: $args" } }

function Install-Env([string]$Name, [scriptblock]$Steps) {
  if ($Only -and $Name -notin $Only) { return }
  $py = Join-Path $H "$Name\Scripts\python.exe"
  $done = Join-Path $H "$Name\.strudy-ready"
  $busy = Join-Path $H "$Name.strudy-installing"
  if ((Test-Path $py) -and -not (Test-Path $busy)) {
    # Hazır, ya da bu betikten önce kurulmuş çalışan bir ortam: dokunulmaz.
    if (-not (Test-Path $done)) { New-Item -ItemType File -Force $done | Out-Null }
    Write-Host "hazır      ortam $Name"; return
  }
  Write-Host "kuruluyor  ortam $Name"
  # Hiçbir şey silinmez. Yarıda kalmış kurulumda adımlar tekrar çalışır; kurulu paketler atlanır.
  New-Item -ItemType File -Force $busy | Out-Null
  if (-not (Test-Path $py)) { Invoke-Checked uv venv --allow-existing --python 3.12 $Name }
  & $Steps
  New-Item -ItemType File -Force $done | Out-Null
  Remove-Item -Force $busy
}

# Main pipeline: PDF, alignment, assembly, video, local summary, lesson checks
Install-Env main {
  Invoke-Checked uv pip install --python main\Scripts\python.exe @torch pypdfium2 numpy soundfile pillow transformers `
    huggingface_hub inflect pip-licenses av onnxruntime lingua-language-detector
}

# Ming-3.0-tts 0.5B (MIT): pins torch 2.6 / transformers 4.46.3
Install-Env ming {
  if (-not (Test-Path ming-repo)) { Invoke-Checked git clone --depth 1 https://github.com/inclusionAI/Ming-3.0-tts.git ming-repo }
  Invoke-Checked uv pip install --python ming\Scripts\python.exe torch==2.6.0 torchaudio==2.6.0 --index-url https://download.pytorch.org/whl/cu124
  Invoke-Checked uv pip install --python ming\Scripts\python.exe -r ming-repo\requirements.txt
}

# VoxCPM2 (Apache-2.0)
Install-Env voxcpm {
  Invoke-Checked uv pip install --python voxcpm\Scripts\python.exe voxcpm @torch
}

# Kokoro-82M (Apache-2.0)
Install-Env kokoro {
  Invoke-Checked uv pip install --python kokoro\Scripts\python.exe "kokoro>=0.9.4" "misaki[en]" soundfile @torch `
    "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
}

Write-Host "Ortamlar hazır: $H"
