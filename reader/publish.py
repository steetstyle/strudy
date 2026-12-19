"""Yayın sunucusu için çıktıları yerelde hazırlar. GPU işleri bu bilgisayarda kalır.

    python reader/publish.py                  # stüdyo ve video ders anlık görüntüsünü yazar
    python reader/publish.py --bundle D:/strudy-data   # ayrıca yayınlanacak dosyaları bu klasöre eşitler

1. Anlık görüntü: her kayıt ve sürüm için stüdyo kataloğu, önbellekteki çizim/video sonuçları ve hazır
   video ders verisi output/updated/published/studio/<id>.<sürüm>.json dosyasına yazılır. Yayın modundaki
   sunucu üretim yapamaz. Bu dosyaları okur.
2. Paket (--bundle): yalnızca sunulan dosya türleri (JSON, ses, video, görüntü, altyazı) kopyalanır.
   WAV ara dosyaları, günlükler, kaynak PDF'ler ve betikler pakete girmez. Değişmeyen dosyalar atlanır.
   Paket klasörünü sunucudaki veri birimine (STRUDY_OUTPUT) yükle. Bkz. reader/DEPLOY.md
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api
import config


def snapshot(settings: config.Settings, log=print) -> dict[str, int]:
    from studio import studio  # Yerel boru hattı
    counts = {'records': 0, 'parts': 0, 'lessons': 0, 'skipped': 0}
    folder = settings.updated / 'published' / 'studio'
    folder.mkdir(parents=True, exist_ok=True)
    written = set()
    for edition, index_name in api.EDITIONS.items():
        index = api._optional(settings.updated / index_name, {}) or {}
        for doc in sorted(index):
            req = {'id': doc, 'edition': edition}
            try:
                catalog = studio('catalog', req)
            except Exception as exc:  # Eski veya eksik kayıt: atlanır, yayın sunucusu 404 verir.
                log(f'  atlandı {doc}.{edition}: {type(exc).__name__}')
                counts['skipped'] += 1
                continue
            inspect = {}
            for part in range(len(catalog['parts'])):
                for style in api.STYLES:
                    result = studio('inspect', {**req, 'part': part, 'style': style, 'fingerprint': catalog['fingerprint']})
                    if result.get('image'):
                        inspect[f'{part}|{style}'] = result
                        counts['parts'] += 1
            lesson = None
            if edition == 'topics' and catalog.get('kind') == 'paper':
                try:
                    found = studio('lesson', req)
                    lesson = found if found.get('lesson') else None
                except Exception as exc:
                    log(f'  ders okunamadı {doc}: {type(exc).__name__}')
            counts['lessons'] += bool(lesson)
            target = api.snapshot_path(settings, doc, edition)
            target.write_text(json.dumps({'catalog': catalog, 'inspect': inspect, 'lesson': lesson}, ensure_ascii=False), encoding='utf-8')
            written.add(target.name)
            counts['records'] += 1
    for stale in folder.glob('*.json'):
        if stale.name not in written:
            stale.unlink()
    return counts


def bundle(settings: config.Settings, target: Path, log=print, dry_run: bool = False) -> dict[str, int]:
    """output/ klasörünün yayınlanan kısmını target altına eşitler (yalnızca ekler ve günceller).

    Önce kopyalanacak dosyalar listelenir. Hedef diskte yer yetmiyorsa hiçbir şey kopyalanmaz.
    """
    target = target.resolve()
    if target.is_relative_to(settings.output):
        raise SystemExit('Paket klasörü output/ içinde olamaz.')
    counts = {'copied': 0, 'kept': 0, 'bytes': 0}
    pending: list[tuple[Path, Path, int]] = []
    for path in settings.output.rglob('*'):
        if not path.is_file():
            continue
        relative = path.relative_to(settings.output).as_posix()
        if api.media_path(settings, relative) is None and not relative.startswith('updated/published/'):
            continue
        dest = target / relative
        stat = path.stat()
        if dest.is_file() and dest.stat().st_size == stat.st_size and int(dest.stat().st_mtime) >= int(stat.st_mtime):
            counts['kept'] += 1
            continue
        pending.append((path, dest, stat.st_size))
    need = sum(size for *_, size in pending)
    probe = target
    while not probe.exists():
        probe = probe.parent
    free = shutil.disk_usage(probe).free
    if dry_run:
        log(f'  {len(pending)} dosya kopyalanacak ({need / 1e9:.2f} GB), hedefte {free / 1e9:.2f} GB boş')
        return {**counts, 'copied': len(pending), 'bytes': need}
    if need > free - 512 * 2**20:  # 512 MB pay bırakılır.
        raise SystemExit(f'Hedefte yer yok: {need / 1e9:.2f} GB gerekli, {free / 1e9:.2f} GB boş. Başka bir disk seç.')
    for path, dest, size in pending:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, dest)
        counts['copied'] += 1
        counts['bytes'] += size
    return counts


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--bundle', type=Path, help='yayınlanacak dosyaları bu klasöre eşitle')
    ap.add_argument('--skip-snapshot', action='store_true', help='yalnızca paketi güncelle')
    ap.add_argument('--dry-run', action='store_true', help='paketi kopyalamadan boyutunu göster')
    a = ap.parse_args()
    settings = config.load()
    if not a.skip_snapshot:
        print('Stüdyo anlık görüntüsü yazılıyor…', flush=True)
        c = snapshot(settings)
        print(f"  {c['records']} kayıt, {c['parts']} hazır görsel, {c['lessons']} video ders, {c['skipped']} atlandı")
    if a.bundle:
        print(f'Paket eşitleniyor: {a.bundle}', flush=True)
        c = bundle(settings, a.bundle, dry_run=a.dry_run)
        if not a.dry_run:
            print(f"  {c['copied']} dosya kopyalandı ({c['bytes'] / 1e9:.2f} GB), {c['kept']} dosya değişmedi")


if __name__ == '__main__':
    main()
