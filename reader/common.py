"""Shared paths and small helpers for the reader pipeline."""
from __future__ import annotations

import glob
import json
import os
import shutil
from pathlib import Path


def _load_env(path: Path) -> None:
    """Proje kökündeki .env değerlerini (ör. model seçimi) boru hattına aktarır. Ortam değişkeni önce gelir."""
    from config import read_env_file
    for key, value in read_env_file(path).items():
        if value and key not in os.environ:
            os.environ[key] = value


_load_env(Path(__file__).resolve().parent.parent / ".env")
PROJECT = Path(os.environ.get("STRUDY_PROJECT",Path(__file__).resolve().parent.parent)).resolve()
OUTPUT = Path(os.environ.get("STRUDY_OUTPUT", PROJECT / "output")).resolve()
EXTRACTION_VERSION = 2
# Heavy, re-creatable state (venvs, model repos, caches) lives outside the OneDrive-synced project.
HOME = Path(os.environ.get("STRUDY_HOME", Path.home() / ".strudy"))
CACHE = HOME / "cache"

ENGINE_PYTHON = {
    "ming": HOME / "ming" / "Scripts" / "python.exe",
    "voxcpm": HOME / "voxcpm" / "Scripts" / "python.exe",
    "kokoro": HOME / "kokoro" / "Scripts" / "python.exe",
}


def default_pdf() -> Path:
    pdfs = sorted(PROJECT.glob("*.pdf"))
    if not pdfs:
        raise SystemExit("Proje klasöründe PDF bulunamadı.")
    return pdfs[0]


def ffmpeg(name: str = "ffmpeg") -> str:
    found = shutil.which(name)
    if found:
        return found
    pattern = str(Path.home() / "AppData/Local/Microsoft/WinGet/Packages/Gyan.FFmpeg*/*/bin" / f"{name}.exe")
    hits = sorted(glob.glob(pattern))
    if hits:
        return hits[-1]
    raise SystemExit(f"{name} bulunamadı. Kurulum: winget install Gyan.FFmpeg")


def read_json(path: Path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: Path, data, indent=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=indent)
    os.replace(tmp, path)
