# Strudy'yi yayına alma

Üretim (ses, özet, çizim, video) GPU'nun bulunduğu bu bilgisayarda kalır. Yayın sunucusu yalnızca hazır
çıktıları ve uygulamayı sunar. Model, GPU, ffmpeg veya Python paketi gerekmez. Sunucu Python standart
kütüphanesiyle çalışır.

```
bu bilgisayar (local)                          yayın sunucusu (published, Docker)
produce-all.cmd → output/                       /data  ← paket klasörü (salt okunur)
publish.py     → anlık görüntü + paket  ──yükle──►  serve.py → /api/v1/*, /output/*, uygulama (/)
```

> **İçerik hakları.** Araçların lisansı, okunan kitabın veya makalenin telif hakkını kapsamaz. Telifli bir
> kitabın sesli, yazılı ya da video özetini başkalarına açmak için hak sahibinden izin gerekir. Sunucuyu
> başkalarına açacaksan `STRUDY_ACCESS_TOKEN` tanımla ve yalnızca yayın hakkın olan kayıtları pakete koy.
> arXiv makalelerinde lisans makaleye göre değişir; yalnızca yeniden dağıtıma izin verenleri (ör. CC BY) yayınla.

## 1. Çıktıları yerelde hazırla

Proje kökünde, ana Python ortamıyla:

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
& $py reader\publish.py --bundle D:\strudy-data --dry-run   # boyutu ve hedefteki boş yeri gösterir
& $py reader\publish.py --bundle D:\strudy-data             # anlık görüntüyü yazar, dosyaları eşitler
```

- **Anlık görüntü:** her kayıt ve sürüm için stüdyo kataloğu, önbellekteki hazır çizimler ve video ders
  verisi `output/updated/published/studio/` altına yazılır. Yayın sunucusu üretim yapamadığı için bunları okur.
  Yeni çizim veya video ders ürettikten sonra komutu tekrar çalıştır.
- **Paket:** yalnızca sunulan dosya türleri kopyalanır (JSON, M4A, MP4, PNG/JPG/WebP, VTT, SVG, HTML).
  Kaynak PDF'ler, WAV ara dosyaları, günlükler ve betikler pakete girmez. Değişmeyen dosyalar atlanır.
  Hedef diskte yer yetmezse hiçbir şey kopyalanmaz. Tüm kütüphane yaklaşık 18 GB tutar.
- Paket klasörü `output/` içinde olamaz. `--skip-snapshot` yalnızca paketi günceller.

Paketi sunucuya taşı, ör. `rsync -av --delete D:/strudy-data/ sunucu:/srv/strudy-data/` veya `scp`.

## 2. Sunucuyu çalıştır (Docker)

Sunucuda depo kopyası ve Docker Compose v2 gerekir. İmaj, web uygulamasını derlerken Kit kaynaklarını
GitHub'dan sabit bir committen indirir. Derleme sırasında internet erişimi gerekir.

```sh
cp .env.example .env          # STRUDY_ACCESS_TOKEN, STRUDY_DATA_DIR ve gerekiyorsa STRUDY_DOMAIN
python3 -c "import secrets; print(secrets.token_urlsafe(32))"   # belirteç üret
docker compose up -d --build                  # http://SUNUCU:8765
docker compose --profile tls up -d --build    # Caddy ile HTTPS: https://STRUDY_DOMAIN
```

HTTPS profili için alan adının DNS kaydı sunucuyu göstermeli, 80 ve 443 portları açık olmalı. `.env` içinde
`STRUDY_TRUST_PROXY=1` ve `STRUDY_COOKIE_SECURE=1` olsun. Bu durumda 8765 portunu dışarıya açma:
`STRUDY_PUBLISH_PORT=127.0.0.1:8765` yaz.

Docker olmadan da çalışır (Python 3.11+):

```sh
STRUDY_MODE=published STRUDY_OUTPUT=/srv/strudy-data STRUDY_APP_DIR=/srv/strudy-app python3 reader/serve.py
```

Kapsayıcı salt okunur dosya sistemiyle, ayrıcalıksız kullanıcıyla çalışır. Durum denetimi
`/api/v1/health` adresini kullanır. Uygulamayı güncellemek için `git pull && docker compose up -d --build`.
Verileri güncellemek için paketi tekrar eşitle. Yeniden başlatma gerekmez.

Docker herhangi bir sağlayıcıda çalışır (VPS, Fly.io, Render, Railway). Veri birimi 20 GB'tan büyük olmalı.
Platform `PORT` ortam değişkeni veriyorsa sunucu onu kullanır.

## 3. Uygulamayı derle

Uygulama `reader/app` altındadır (Expo, iOS + Android + web). Ayrıntılar: [app/README.md](app/README.md).

- **Web:** Docker imajı web sürümünü kendisi derler ve `/` adresinde sunar. Aynı adresten açıldığı için
  ayrı bir API adresi veya CORS gerekmez.
- **Android / iOS:** derlemeden önce `reader/app/.env` dosyasına `EXPO_PUBLIC_STRUDY_API_URL=https://alan-adin`
  yaz. Boş bırakırsan uygulama ilk açılışta sunucu adresini sorar. Belirteç cihazın güvenli deposunda saklanır.
  - Expo hesabıyla bulutta: `npx eas-cli build --platform android` veya `--platform ios`
    (EAS ücretsiz katmanı vardır, mağaza dağıtımı için Apple ve Google geliştirici hesabı gerekir).
  - Yerelde Android: `npx expo prebuild --platform android`, ardından `npx expo run:android --variant release`
    (Android Studio ve JDK gerekir).
  - Yerelde iOS yalnızca macOS ve Xcode ile derlenir.

## API

Tüm yanıtlar JSON'dur. `STRUDY_ACCESS_TOKEN` tanımlıysa health dışındaki her istek belirteç ister:
mobil uygulama `Authorization: Bearer <belirteç>` başlığıyla, web uygulaması `POST /api/v1/session`
ile giriş yapıp HttpOnly çerezle gönderir. Çerezde belirtecin kendisi değil, ondan türetilen HMAC saklanır.

| Yöntem ve yol | Açıklama |
|---|---|
| `GET /api/v1/health` | Sürüm, mod, üretim açık mı, belirteç gerekli mi. Belirteç istemez. |
| `POST /api/v1/session` | `{"token": "..."}` doğruysa oturum çerezi verir. |
| `GET /api/v1/library` | Kütüphane satırları, dinleme ve konu dizinleri, birleşik kitap, üretim durumu. |
| `GET /api/v1/records/<id>?edition=listen\|topics\|deep` | Tek kayıt ve medya kök yolu (`base`). |
| `GET /api/v1/reading/<id>` | Tam metin, sayfa konumları, özetler, konu metni. |
| `GET /api/v1/review` | Video ders sahne denetimi özeti. |
| `POST /mcp` | MCP (Streamable HTTP, JSON-RPC). Belirteç veya bu bilgisayar. Aşağıda: Dış uygulamalar. |
| `GET /api/v1/remote?after=N` | Açık uygulama için uzun bekleme: MCP'den gelen komutlar. |
| `GET /api/v1/sources` | Yerel mod, bu bilgisayar: `sources/` içindeki PDF'lerin üretim durumu. |
| `POST /api/v1/sources` | Yerel mod, bu bilgisayar: PDF yükler (gövde PDF, `X-Filename`, `X-Strudy: upload`, `?replace=1`). |
| `POST /api/v1/sources/arxiv` | Yerel mod, bu bilgisayar: `{"id": "1706.03762"}` makaleyi arXiv'den indirir. |
| `POST /api/v1/sources/retry` | Yerel mod, bu bilgisayar: başarısız PDF'i yeniden sıraya alır. |
| `POST /api/v1/studio/<action>` | `catalog`, `inspect`, `lesson`. Yerel modda ayrıca `draw`, `video`, `produce`. `X-Strudy: studio` başlığı gerekir. |
| `GET /output/<yol>` | Medya. Range destekler. Yalnızca izinli dosya türleri, gizli klasörler ve `..` reddedilir. |

Yayın modunda üretim istekleri 403 döner. Başka bir kaynaktan gelen tarayıcı isteği yalnızca
`STRUDY_ALLOWED_ORIGINS` listesindeyse kabul edilir. Yerel modda üretim yalnızca bu bilgisayardan
(loopback) gelen isteklerle başlar.

### Uygulamadan başka bir sunucuya bağlanmak

Uygulamadaki **Sunucu seç** düğmesi (kütüphanenin sağ üstü) kayıtlı sunucular arasında geçiş yapar ve yeni
sunucu ekler (adres ve gerekiyorsa erişim belirteci). Mobilde belirteç cihazın güvenli deposunda, sunucu
başına ayrı saklanır.

Web uygulaması açıldığı sunucudan başka bir sunucuya bağlanacaksa, **bağlanılan** sunucunun `.env`
dosyasında uygulamanın açıldığı adres izinli olmalıdır:

```ini
STRUDY_ALLOWED_ORIGINS=https://strudy.example.com,http://localhost:8766
```

Bu durumda uygulama belirteci `Authorization` başlığıyla gönderir. Ses, video ve görüntü istekleri başlık
taşıyamadığı için `POST /api/v1/session` yanıtındaki medya anahtarı adrese `?k=` olarak eklenir. Bu anahtar
belirteçten türetilir, yalnızca `/output/` dosyalarını açar ve API'ye erişim vermez. Belirteç değişince
anahtar da geçersiz olur.

### Dış uygulamalar (MCP)

Her Strudy sunucusu (yerel veya yayın) `POST /mcp` adresinde bir MCP sunucusu açar (Streamable HTTP, JSON
yanıt). Claude ve diğer MCP istemcileri buna bağlanıp kütüphanede arar ve o sunucuya bağlı açık web ve mobil
uygulamaları yönetir. Uygulamadaki **Sunucu seç → Dış uygulamalar (MCP)** sayfası seçili sunucunun adresini ve
hazır bağlantı komutlarını gösterir:

```powershell
claude mcp add --transport http strudy https://strudy.example.com/mcp --header "Authorization: Bearer <BELİRTEÇ>"
```

| Araç | Ne yapar |
| --- | --- |
| `library_search`, `record_details` | Kütüphanede arar, kaydın sürelerini ve bölümlerini verir. |
| `app_open` | Açık uygulamada sayfa veya kayıt açar (`listen`, `read`, `lesson`, `studio`, `sources`...). |
| `app_playback` | Oynat, duraklat, saniyeye git, hız. |
| `app_show` | Uygulamada A2UI v1.0 kartı gösterir (başlık, metin, düğmeler veya tam `createSurface`). |
| `app_state` | Açık sayfa, oynatma durumu ve karttaki düğme seçimleri. |
| `sources_status`, `add_arxiv`, `retry_source` | Kaynaklarım. Yalnızca yerel modda ve bu bilgisayardan. |

Erişim: `STRUDY_ACCESS_TOKEN` tanımlıysa `Authorization: Bearer` gerekir; tanımlı değilse MCP yalnızca bu
bilgisayardan açılır. Tarayıcıdan gelen istekte `Origin` izinli olmalıdır. Uygulama komutları
`GET /api/v1/remote` uzun beklemesiyle alır, durumunu `POST /api/v1/remote/state`, kart olaylarını
`POST /api/v1/remote/event` ile bildirir (`X-Strudy: remote`). Kullanıcı Dış uygulamalar sayfasındaki
**Uygulamayı yönetme izni** ile bu cihazda komut almayı kapatabilir. Komut kuyruğu bellektedir, sunucu
yeniden başlayınca boşalır.

Tüm ayarlar ve varsayılanları: [.env.example](../.env.example).
