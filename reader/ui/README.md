# Strudy arayüzü

[Kütüphane](http://127.0.0.1:8766/reader/player/library.html) ve [telefon önizlemesi](http://127.0.0.1:8766/reader/player/phone.html) mevcut yerel sunucuda çalışır. Adres bilgisayarın kendisine aittir. Sunucunun ağ erişimi değiştirilmedi. Tarayıcıda çalışırken yazı tipleri, görseller, ses ve karar kuralları yerelden yüklenir.

## Ekranlar

- Bir kaydın başlığı metin ve dinleme ekranını açar. Üç nokta menüsü mevcut dinleme, okuma ve video seçeneklerini gösterir. Yer imleri ve dinleme geçmişi bu tarayıcıda saklanır.
- [Karar görünümünde](http://127.0.0.1:8766/reader/player/phone.html?decisions=1) bir kaydın üç nokta menüsünü açıp **Karar akışı** bölümünü genişlet. **Şu anki durum** ve **Adım adım** görünümleri aynı A2UI yüzeyine bağlıdır.
- Süre filtresi kaydın toplam süresini kullanır. Sınır 600 saniyedir. Filtre açıkken daha uzun bir kaydın devam düğmesi de gizlenir.
- **İçerik** bölüm veya pasaj değiştirir. Oynatma çubuğundaki başlık okunan cümleye döner. Tam metin ekranında **Okuma araçları** özet, kaynak ve çalışma seçeneklerini açar.

## Makaleyi görsel anlatımla izle

[Dikkat mekanizması örneği](http://127.0.0.1:8766/reader/player/studio.html?id=p03_vaswani2017&edition=topics&lesson=1&t=174) veya kütüphanede **… → Video → Makaleyi görsel anlatımla izle**. **Bölüm rehberi** içindeki bir durağa dokunarak o cümleden başlat. **Kaynağı aç** PDF'ye gider. Videonun dil menüsünden İngilizce altyazıyı açabilirsin. **Bölümü pekiştir** etkin bölümün uygun kaynak ifadelerini boşluk doldurma sorularına dönüştürür.

Girdi olarak mevcut kapsamlı İngilizce sesli özet ve kelime zamanları kullanılır. Her cümle bir sahneye gider. Model aynı cümleden iki vurgu ve her bölüm için cümle numaraları önerir. Gösterilen ifadeler özgün sözcük dizisine eşlenir. Anlatıma özgü çizim varsa o şema, ölçülebilir bir oran varsa yüzdelik ölçek, diğer durumlarda kavramlar ve kaynak paragrafı kullanılır. Numaralı kavram çifti metindeki sırayı gösterir. Bir ilişkiyi kanıtlamaz. Bazı kaynaklar farklı sonuçlar bildirdiğinde geniş bağlamı PDF'den incele.

Yeni bir makalenin kapsamlı özeti hazır olunca videoyu aynı menüden oluşturabilirsin. Toplu üretim için proje kökünde ana Python ortamından `python reader/lesson_video.py` çalıştır. İsteğe göre tek kayıt kimliği ekle. Yerel Ollama, kurulu model, Pillow, PyAV, FFmpeg ve `output/updated` altındaki kaynak sayfa görüntüleri gerekir. `output/updated/lessons/<id>/index.json` geçerli MP4, WebVTT, kapak ve denetim sonuçlarını içerir. Video ekranı bilgisayardaki yerel sunucuda çalışır.

### Yöntem ve sınırlar

- [AudienceDeck, 11 Aralık 2026 ön baskısı](https://arxiv.org/abs/2612.18405) sonuçları koşullarıyla ilişkilendiriyor. Buradaki daha basit denetim, kaynak sırasını korur ve İngilizce koşul, karşıtlık ve istisna ifadeleri için bölüm rehberine ek durak koyar. Otomatik anlam doğrulaması sınırlıdır.
- [MINARD, EMNLP 2026](https://aclanthology.org/2026.emnlp-main.131/) anlatılan kısmı görseldeki bölgeye bağlar. Strudy sözcük zamanlarıyla şema adımlarını ve mümkün olduğunda PDF satırındaki vurguyu eşleştirir. Araştırmadaki görsel model burada çalıştırılmaz.
- [SGA, EMNLP Findings 2026](https://aclanthology.org/2026.findings-emnlp.454/) geometrik çakışmaları denetler. Strudy metin sınırlarını çizimden önce ölçer. Çakışan etiket küçültülür. Sorun sürerse üretim hata verir.
- [EffectivePresentationScorer, Haziran 2026 ön baskısı](https://arxiv.org/abs/2606.28531) kavramların videoda geçmesiyle izleyicinin anlayabilmesi arasındaki farkı inceler. Bölüm soruları, kaynak cümlesine dönüş ve alıştırmalar öğrenmeyi desteklemek içindir. Öğrenme başarısı için kullanıcı çalışması yapılmadı.

## Görsel stüdyo

[Örnek pasajı aç](http://127.0.0.1:8766/reader/player/studio.html?id=p03_vaswani2017&edition=topics&t=163.7&decisions=1). Dinlerken **Üret** bağlantısı etkin cümlenin bulunduğu parçayı açar. Kütüphaneden **… → Üret → Görsel stüdyoyu aç** yoluyla da ulaşabilirsin. Kitabın birleşik kaydında süre, bulunduğun bölümün saatine çevrilir.

1. Pasajı seç. Uzun pasajlar cümle sınırlarında en fazla altı cümlelik parçalara ayrılır. Tek cümle 75 saniyeyi geçmediği sürece her parça en fazla 75 saniyedir. Parçanın hangi sırada olduğu listede görünür.
2. **Otomatik** modelin önerdiği düzeni kullanır. **Harita** aynı konudaki kavramları bir merkez etrafında gösterir. **Akış** cümle sırasını izler. Bağlantılar nedensellik ifade etmez.
3. **Şekil oluştur** ile PNG hazırla. **Sesli video oluştur** aynı sahneleri mevcut ses ve kelime zamanlarıyla 720 × 1280 MP4 olarak işler. Bir etikete dokunarak o cümleye geç. **PNG** veya **MP4** bağlantısından yerel dosyayı indir.
4. En az iki farklı etiket ve uygun bir kaynak cümlesi olduğunda **Kendini dene** ile boşluk doldur. A2UI Decisions yanıtı kaynak ifadeyle eşleştirir.

Sunucuyu proje kökünde `python reader/serve.py --port 8766` ile çalıştır. Yeni üretim için Ollama'da kurulu yerel `qwen3:1.7b`, Pillow ve FFmpeg gerekir. Alternatif bir yerel modeli sunucuyu başlatmadan önce `STRUDY_STUDIO_MODEL` ile seçebilirsin. Kaynak metin yalnızca yerel Ollama'ya gönderilir. Modelin seçtiği etiket seslendirilen cümlede geçmezse stüdyo cümleden bir sözcük seçer ve bunu kaynak kartında belirtir. Başlık, zaman kodları ve anlatım kayıttan gelir. Model simgeyi ve düzeni seçer. Çizim ve animasyon kodla üretilir.

Çıktılar `output/updated/studio` altında önbelleğe alınır. Ses, metin, model adı veya üretim sürümü değiştiğinde yeni kayıt açılır. Tarayıcı yalnızca katalogdan kimlik, sürüm, kayıt imzası, parça numarası ve düzen gönderir. Aynı anda tek bir üretim yapılır. Bu özelliği kullanmak için yerel Python sunucusu gerekir.

## Geliştirme

Kaynak [Kit UI chore/expo-sdk-58](https://github.com/steetstyle/kit/tree/e6a22ee64a106fd4fb843d63003580b3bca45d99) sürümüne sabitlendi. React web bileşenleri, A2UI ve Decisions bu sürümden derlenir. Dinleme, PDF ve alıntı eşleme kodları mevcut tarayıcı oynatıcısında çalışmaya devam eder. Ortak temayı Kit oluşturur. Kapak çizimlerinin renkleri ayrı bir dosyada tutulur.

Hazır dosyalar `reader/player/assets` içindedir. Yeniden derlemek için Node 24, Git ve pnpm 10 ile `reader/ui` içinde çalıştır.

```sh
pnpm install --frozen-lockfile
pnpm run sync-kit
pnpm test
pnpm run build
```

İlk iki adım bağımlılıkları indirir. Uygun sürüm zaten çekildiyse `node sync-kit.mjs <kit-dizini>` kullanılabilir. Bu komut commit değerini doğrular ve temayı yalnızca `.kit` kopyasında oluşturur. Uygulama sunucusu üretim dosyalarını doğrudan sunar.

`src/actions.ts` yerel katalog ve dinleme konumlarından izinli eylemleri oluşturur. `src/editions.tsx` Kit A2UI yüzeyini gösterir. Karar tablosu son geçerli sürümü önceliklendirir. Yeni kayıt yoksa yalnızca kullanılabilir eylemler kalır. A2UI çıktısı ile gelen anahtarlar kaydın izinli listesiyle karşılaştırılır. Bu işlemler için bir sunucu modeline istek atılmaz.
