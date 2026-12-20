#!/bin/bash
# macOS dependencies for produce.py and the Kokoro worker.
set -euo pipefail
cd "$(dirname "$0")/.."
home="${STRUDY_HOME:-$HOME/.strudy}"
export UV_HTTP_TIMEOUT=300
for env in main kokoro; do
  if [[ ! -x "$home/$env/bin/python" ]]; then
    uv venv --python 3.12 "$home/$env"
  fi
done
uv pip install --python "$home/main/bin/python" torch torchaudio pypdfium2 numpy soundfile pillow \
  transformers huggingface_hub inflect pip-licenses av onnxruntime lingua-language-detector sentencepiece resvg-py==0.5.0 defusedxml svg.path==7.1
if [[ "${STRUDY_MANIM:-0}" == 1 ]]; then
  uv pip install --python "$home/main/bin/python" manim==0.22.1
fi
uv pip install --python "$home/kokoro/bin/python" 'kokoro>=0.9.4' 'misaki[en]' soundfile 'torch==2.10.0' 'transformers==4.57.6' \
  'en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl'
"$home/main/bin/python" reader/models.py
"$home/main/bin/python" reader/models.py --check
