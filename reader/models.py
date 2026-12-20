"""Seçili modelleri denetler, eksik olanları indirir. Belge verisi gönderilmez.

    python reader/models.py            # eksikleri indir
    python reader/models.py --check    # yalnızca denetle, eksik varsa çıkış kodu 1

Seçim .env dosyasından okunur (bkz. .env.example):
    STRUDY_TEXT_MODEL    Ollama metin modeli        (varsayılan qwen3:1.7b)
    STRUDY_VISION_MODEL  Ollama görsel denetim      (varsayılan qwen3-vl:2b-instruct)
    STRUDY_VOICE_ENGINE  voxcpm | ming | kokoro      (varsayılan voxcpm)
Ana ortamın Python'u ile çalıştır (huggingface_hub orada kurulu).
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common  # noqa: F401  # .env'i de yükler

OLLAMA = 'http://127.0.0.1:11434'
VOICE_REPOS = {'voxcpm': 'openbmb/VoxCPM2', 'ming': 'inclusionAI/Ming-3.0-tts-0.5b', 'kokoro': 'hexgrad/Kokoro-82M'}
ENCODERS = ['sentence-transformers/all-MiniLM-L6-v2', 'cross-encoder/ms-marco-MiniLM-L-6-v2',
            'cross-encoder/nli-deberta-v3-small']
ALIGN = 'facebook/wav2vec2-large-960h-lv60-self'
WEIGHTS = ['*.json', '*.safetensors', '*.txt', '*.model', '*.pt', '*.pth', '*.bin', '*.yaml', '*.py']
RESERVE = 3 * 2**30  # İndirmeden sonra diskte en az 3 GB boş kalmalı.


def selection() -> dict[str, str]:
    voice = (os.environ.get('STRUDY_VOICE_ENGINE') or 'voxcpm').lower()
    if voice not in VOICE_REPOS:
        raise SystemExit(f'STRUDY_VOICE_ENGINE {sorted(VOICE_REPOS)} değerlerinden biri olmalı, {voice!r} verildi.')
    return {
        'text': os.environ.get('STRUDY_TEXT_MODEL') or 'qwen3:1.7b',
        'vision': os.environ.get('STRUDY_VIDEO_JUDGE') or os.environ.get('STRUDY_VISION_MODEL') or 'qwen3-vl:2b-instruct',
        'voice': voice,
    }


def gb(n: int) -> str:
    return f'{n / 1e9:.1f} GB'


def hf_cached(repo: str) -> bool:
    from huggingface_hub import try_to_load_from_cache
    config = try_to_load_from_cache(repo, 'config.json')
    if not isinstance(config, str):
        return False
    snapshot = Path(config).parent
    return any(next(snapshot.rglob(p), None) for p in ('*.safetensors', '*.bin', '*.pt', '*.pth'))


def hf_plan(repo: str) -> tuple[list[str], int]:
    """İndirilecek dosya kalıpları ve toplam boyut. safetensors varsa eski biçimli kopyalar atlanır."""
    from huggingface_hub import HfApi
    info = HfApi().model_info(repo, files_metadata=True)
    names = {s.rfilename: s.size or 0 for s in info.siblings}
    patterns = list(WEIGHTS)
    if any(n.endswith('.safetensors') for n in names):
        patterns = [p for p in patterns if p not in ('*.bin', '*.pt', '*.pth')]
    size = sum(v for n, v in names.items() if any(Path(n).match(p) for p in patterns))
    return patterns, size


def hf_fetch(repo: str) -> None:
    from huggingface_hub import snapshot_download
    patterns, size = hf_plan(repo)
    room(size, repo)
    print(f'  indiriliyor {repo} ({gb(size)})', flush=True)
    snapshot_download(repo, allow_patterns=patterns)


def room(size: int, what: str) -> None:
    from huggingface_hub.constants import HF_HUB_CACHE
    probe = Path(HF_HUB_CACHE)
    while not probe.exists():
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if size + RESERVE > free:
        raise SystemExit(f'Diskte yer yok: {what} için {gb(size)} gerekiyor, {gb(free)} boş '
                         f'(en az {gb(RESERVE)} boş kalmalı). Yer açıp tekrar çalıştır.')


def ollama_tags() -> set[str] | None:
    try:
        with urllib.request.urlopen(OLLAMA + '/api/tags', timeout=3) as r:
            names = {m['name'] for m in json.load(r).get('models', [])}
    except Exception:
        return None
    return names | {n.removesuffix(':latest') for n in names}


def clip_missing() -> bool:
    import hashlib
    import setup_lesson_review as clip
    return any(not (p := clip.FOLDER / n.split('/')[-1]).is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != d
               for n, d in clip.FILES.items())


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true', help='indirme yapmadan denetle')
    a = ap.parse_args()
    os.environ.pop('HF_HUB_OFFLINE', None)
    os.environ.pop('TRANSFORMERS_OFFLINE', None)
    pick = selection()
    print(f"Seçim: metin {pick['text']}, görsel {pick['vision']}, ses {pick['voice']}", flush=True)
    missing: list[str] = []

    for repo in [*ENCODERS, ALIGN, VOICE_REPOS[pick['voice']]]:
        if hf_cached(repo):
            print(f'  hazır      {repo}')
        elif a.check:
            missing.append(repo)
            try:
                print(f'  eksik      {repo} ({gb(hf_plan(repo)[1])})')
            except Exception:
                print(f'  eksik      {repo}')
        else:
            hf_fetch(repo)

    from slide_alignment import MODEL as turkish_model, model_path
    from huggingface_hub.errors import LocalEntryNotFoundError
    try:
        path = Path(model_path(offline=True))
        if not all((path / name).is_file() for name in ('model.safetensors', 'config.json', 'vocab.json', 'preprocessor_config.json')):
            raise FileNotFoundError(path)
        print(f'  hazır      {turkish_model}')
    except (LocalEntryNotFoundError, FileNotFoundError):
        if a.check:
            missing.append(turkish_model)
            print(f'  eksik      {turkish_model}')
        else:
            room(420 * 2**20, turkish_model)
            model_path(offline=False)

    if clip_missing():
        if a.check:
            missing.append('lesson-clip')
            print('  eksik      CLIP (video ders denetimi, ~0.2 GB)')
        else:
            room(350 * 2**20, 'CLIP')
            import setup_lesson_review
            setup_lesson_review.install()
    else:
        print('  hazır      CLIP (video ders denetimi)')

    tags = ollama_tags()
    if tags is None:
        missing.append('ollama')
        print('  Ollama çalışmıyor, modeller denetlenemedi.')
    for model in dict.fromkeys([pick['text'], pick['vision']]):
        if tags is None:
            continue
        if model in tags:
            print(f'  hazır      {model} (Ollama)')
        elif a.check:
            missing.append(model)
            print(f'  eksik      {model} (Ollama)')
        else:
            print(f'  indiriliyor {model} (Ollama)', flush=True)
            subprocess.run(['ollama', 'pull', model], check=True)

    if a.check and missing:
        print('Eksik: ' + ', '.join(missing))
        return 1
    print('Modeller hazır.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
