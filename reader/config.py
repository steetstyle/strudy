"""Sunucu yapılandırması. Değerler ortam değişkenlerinden, varsa proje kökündeki .env dosyasından okunur.

Ortam değişkeni her zaman .env dosyasındaki değerden önce gelir. Ayrıntılar: .env.example
Yalnızca standart kütüphane kullanılır, böylece yayın imajı boru hattının ağır bağımlılıklarını içermez.
"""
from __future__ import annotations

import hashlib
import hmac
import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT = Path(__file__).resolve().parent.parent
MODES = ('local', 'published')
# `pnpm run build:web` çıktısı. Varsa sunucu uygulamayı / adresinde sunar.
DEFAULT_APP = PROJECT / 'reader' / 'app' / 'dist'


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE satırları. Boş satır, # yorumları ve tırnaklı değerler desteklenir."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, value = line.split('=', 1)
        key, value = key.strip().removeprefix('export ').strip(), value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in '"\'':
            value = value[1:-1]
        elif ' #' in value:
            value = value.split(' #', 1)[0].rstrip()
        values[key] = value
    return values


def _flag(value: str | None, default: bool) -> bool:
    if value is None or value == '':
        return default
    if value.lower() in ('1', 'true', 'yes', 'on', 'evet'):
        return True
    if value.lower() in ('0', 'false', 'no', 'off', 'hayir', 'hayır'):
        return False
    raise ValueError(f'Geçersiz açık/kapalı değeri: {value!r}')


@dataclass(frozen=True)
class Settings:
    mode: str = 'local'
    host: str = '127.0.0.1'
    port: int = 8765
    output: Path = PROJECT / 'output'
    sources: Path = PROJECT / 'sources'
    app_dir: Path | None = None
    access_token: str = ''
    allowed_origins: tuple[str, ...] = ()
    cookie_secure: bool = False
    legacy_player: bool = True
    trust_proxy: bool = False
    extra: dict[str, str] = field(default_factory=dict, compare=False, repr=False)

    @property
    def generation(self) -> bool:
        """Görsel ve video üretimi yalnızca yerel modda, GPU'nun bulunduğu bilgisayarda çalışır."""
        return self.mode == 'local'

    @property
    def updated(self) -> Path:
        return self.output / 'updated'

    def session_value(self) -> str:
        """Çerezde belirtecin kendisi değil, ondan türetilen bir değer saklanır."""
        return hmac.new(self.access_token.encode(), b'strudy-session-v1', hashlib.sha256).hexdigest()

    def media_key(self) -> str:
        """Yalnızca /output/ dosyalarını okumaya yeten ayrı anahtar. Başka bir adresten açılan web uygulaması
        <audio>, <video> ve <img> isteklerine başlık ekleyemediği için adrese ?k= olarak eklenir."""
        return hmac.new(self.access_token.encode(), b'strudy-media-v1', hashlib.sha256).hexdigest()[:40]

    def origin_allowed(self, origin: str | None) -> bool:
        return bool(origin) and ('*' in self.allowed_origins or origin in self.allowed_origins)


def load(environ: dict[str, str] | None = None, env_file: Path | None = None) -> Settings:
    env = dict(read_env_file(env_file if env_file is not None else PROJECT / '.env'))
    env.update(os.environ if environ is None else environ)
    get = lambda key, default='': env.get(key, default).strip()
    mode = get('STRUDY_MODE', 'local').lower()
    if mode not in MODES:
        raise ValueError(f'STRUDY_MODE {MODES} değerlerinden biri olmalı, {mode!r} verildi.')
    published = mode == 'published'
    port = int(get('STRUDY_PORT') or get('PORT') or 8765)
    if not 0 < port < 65536:
        raise ValueError('STRUDY_PORT 1-65535 aralığında olmalı.')
    output = Path(get('STRUDY_OUTPUT') or PROJECT / 'output').expanduser().resolve()
    app = get('STRUDY_APP_DIR')
    origins = tuple(o.strip().rstrip('/') for o in get('STRUDY_ALLOWED_ORIGINS').split(',') if o.strip())
    token = get('STRUDY_ACCESS_TOKEN')
    if token and len(token) < 24:
        raise ValueError('STRUDY_ACCESS_TOKEN en az 24 karakter olmalı.')
    if published and '*' in origins and token:
        raise ValueError('Erişim belirteci varken STRUDY_ALLOWED_ORIGINS=* kullanılamaz. Kaynakları tek tek yaz.')
    return Settings(
        mode=mode,
        host=get('STRUDY_HOST') or ('0.0.0.0' if published else '127.0.0.1'),
        port=port,
        output=output,
        sources=Path(get('STRUDY_SOURCES') or PROJECT / 'sources').expanduser().resolve(),
        app_dir=Path(app).expanduser().resolve() if app else (DEFAULT_APP if (DEFAULT_APP / 'index.html').is_file() else None),
        access_token=token,
        allowed_origins=origins,
        cookie_secure=_flag(env.get('STRUDY_COOKIE_SECURE'), published),
        legacy_player=_flag(env.get('STRUDY_LEGACY_PLAYER'), not published),
        trust_proxy=_flag(env.get('STRUDY_TRUST_PROXY'), False),
    )
