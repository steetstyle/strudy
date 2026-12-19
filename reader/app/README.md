# Strudy uygulaması (React Native)

iOS, Android ve web için tek kod tabanı. Expo SDK 58, expo-router ve [Kit UI](https://github.com/steetstyle/kit)
(`@kit/ui-native`, `@kit/a2ui`, `@kit/decisions`, `@kit/tokens`) kullanır. Kit sürümü `main` dalındaki
sabit bir committir (bkz. `sync-kit.mjs` ve `kit-license.txt`, MIT).

Ekranlar: kütüphane (`/`, sekmeler: Kütüphane, Geçmiş, Kaydedilenler), Kaynaklarım (`/sources`: PDF ve
arXiv ekleme, adım çizelgesi; yalnızca yerel modda), dinleme (`/listen`), okuma ve çalışma (`/read`), görsel
stüdyo (`/studio`), video ders (`/lesson`) ve sahne denetimi (`/review`). **Sunucu seç** düğmesi her
platformda kayıtlı sunucular arasında geçiş yapar; oradan **Dış uygulamalar** (`/integrations`) MCP bağlantı
ayarını gösterir (bkz. [DEPLOY.md](../DEPLOY.md)). Telefonda sekmeler altta sabit çubukta, geniş ekranda üstte durur.

Okuma ekranında düzenlenmiş özeti olan kayıtlar için **Otomatik özet / Düzenlenmiş özet** seçimi, güncellemeden
önceki kayıtlar için **Önceki sürüm** ve tam metinde **PDF sayfası / Akıcı metin / Yalnız ses** görünümleri vardır.
Eski HTML oynatıcı kaldırıldı. `/reader/player/...` adresleri uygulamadaki karşılıklarına yönlendirilir ve
parametreler (`id`, `edition`, `t`, `notes`, `local=1`, `original=1`, `decisions=1`) aynı anlamda çalışır.

## Kurulum

Node 22 ve pnpm 10 gerekir.

```powershell
cd reader\app
node sync-kit.mjs        # Kit paketlerini .kit/ altına indirir ve Strudy temasını üretir
pnpm install
```

## Geliştirme

Uygulama verileri `reader/serve.py` sunucusundan okur. Önce sunucuyu başlat (proje kökünde):

```powershell
& "$env:USERPROFILE\.strudy\main\Scripts\python.exe" reader\serve.py
```

- **Web, sunucuyla aynı adresten:** `pnpm run build:web` derlemesi `dist/` klasörüne yazılır. Sunucu bu
  klasörü bulursa `http://localhost:8765/` adresinde uygulamayı açar.
- **Web, canlı yeniden yükleme ile:** `pnpm web` (http://localhost:8081). Bu durumda proje kökündeki `.env`
  dosyasına `STRUDY_ALLOWED_ORIGINS=http://localhost:8081` ve `reader/app/.env` dosyasına
  `EXPO_PUBLIC_STRUDY_API_URL=http://localhost:8765` yaz.
- **Telefon:** `pnpm start` ile Expo geliştirme sunucusunu aç. Sunucuya telefondan erişilebilmesi için
  `STRUDY_HOST=0.0.0.0` gerekir. Bu, sunucuyu yerel ağa açar. Uygulama ilk açılışta sunucu adresini sorar
  (ör. `http://192.168.1.20:8765`). Expo Go yerine geliştirme derlemesi gerekebilir: `npx expo run:android`.
  Android sürüm derlemeleri şifresiz HTTP'ye izin vermez. Yayın sunucusunu HTTPS ile kullan.

## Denetimler

```powershell
pnpm typecheck
pnpm test
pnpm run lint:tokens
```

## Yayın

Web sürümü Docker imajına dahildir. Android ve iOS derlemesi için: [../DEPLOY.md](../DEPLOY.md#3-uygulamayı-derle).

## Notlar

- Yer imleri, dinleme konumları, işaretler ve ayarlar cihazda saklanır (web: localStorage, mobil:
  AsyncStorage). Anahtarlar eski oynatıcıyla aynıdır. Erişim belirteci mobilde güvenli depoda tutulur.
- Görsel ve video üretimi yalnızca yerel modda, bu bilgisayardan açılan uygulamada çalışır. Yayın
  sunucusunda stüdyo önceden üretilmiş sonuçları gösterir.
