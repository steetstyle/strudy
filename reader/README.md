# PDF Sesli Okuyucu

PDF'i yerelde seslendirir. O an okunan kelimeyi PDF sayfasının üstünde vurgular; tarayıcıda
hızı ayarlanabilir oynatıcı ve bölüm başına 1080p MP4 üretir.

## Apple Silicon ile yerel üretim

Mac’te uv, FFmpeg, Swift ve MLX destekli [Ollama](https://ollama.com/download/mac) gerekir.
Bu kurulum resmî macOS paketiyle denendi. 128 GB bellekli M5 Max için
proje kökündeki `.env` dosyasında şu ayarlar kullanılabilir. Qwen4’ün bu MLX paketi
yaklaşık 37 GB yer kaplar. İki görev aynı dosyaları kullanır.

```dotenv
STRUDY_TEXT_MODEL=qwen4:35b-a3b-dflash2-nvfp4
STRUDY_VISION_MODEL=qwen4:35b-a3b-dflash2-nvfp4
STRUDY_VOICE_ENGINE=kokoro
STRUDY_VOICE=af_heart
PYTORCH_ENABLE_MPS_FALLBACK=1
```

```bash
scripts/setup-mac.sh
~/.strudy/main/bin/python reader/check_mac.py
```

Kurulum ana Python ortamını ve Kokoro ortamını hazırlar, eksik modelleri indirir.
Kontrol, örnek metin ve görüntülerle yerel modelleri, Apple Vision OCR’ı, ses üretimini
ve video kodlamayı sınar. MiniLM, DeBERTa ve Wav2Vec2 için MPS, video için
VideoToolbox seçilir. Donanım desteği bulunmazsa bu adımlar CPU kullanır.

## Makalelerle bütünleşme testleri

[Transformer](https://arxiv.org/abs/1706.03762v7) ve [Türkçe tokenizasyon](https://arxiv.org/abs/2508.14292v3)
makalelerinin testlerde kullanılan sürümlerini indirmek için proje kökünde ana Python ortamını kullan.
İndirme betiği SHA-256 değerlerini doğrular ve farklı bir yerel PDF’nin üzerine yazmaz.
Üretim komutu kütüphanedeki diğer belgeleri de işler. Yalnızca test belgeleri için temiz bir proje kopyası kullan.

```bash
python scripts/fetch-test-papers.py
python reader/produce.py --gate
python reader/produce.py --verify --gate
python -m unittest discover -s reader/tests -v
```

PDF’ler `sources/` altında, ses ve video dahil üretilen dosyalar `output/updated/` altında yerel olarak kalır.

## Tek adımda başlat

Proje kökündeki **scripts/strudy.cmd** dosyasına çift tıkla. Eksik olanı kendisi kurar, hazır olanı atlar:

1. Araçlar: uv, git, ffmpeg ve Ollama (winget ile; kurulum onayını winget sorar).
2. Python ortamları: ana boru hattı ve seçili ses motoru (`%USERPROFILE%\.strudy`).
3. Modeller: Hugging Face modelleri, CLIP ve Ollama modelleri.
4. Web uygulaması (`reader/app/dist` yoksa derlenir).
5. Sunucuyu açar (http://127.0.0.1:8766/), tarayıcıyı açar ve yeni PDF izleyicisini başlatır.

İndirmeden önce diskte yer olup olmadığını denetler. İlk çalıştırma uzun sürer, sonrakiler doğrudan açılır.
`scripts/strudy.cmd -Denetle` hiçbir şey kurmadan neyin eksik olduğunu gösterir, `scripts/strudy.cmd -Kur` yalnızca kurar.
Kapatmak için pencerede Ctrl+C. Port 8766'da eski bir Strudy sunucusu açıksa kapatılmak için onay ister.

**Modeli değiştirmek:** proje kökünde `.env` dosyası oluştur (`.env.example` örnektir) ve ör.
`STRUDY_TEXT_MODEL=qwen3:4b` veya `STRUDY_VOICE_ENGINE=kokoro` yaz. scripts/strudy.cmd seçilen model eksikse indirir.
Varsayılanlar: metin `qwen3:1.7b`, görsel denetim `qwen3-vl:2b-instruct`, ses VoxCPM2 (`mix01_desc`).

## PDF ekleme ve işlem durumu

Üst menüdeki **Kaynaklarım** sekmesinde **PDF ekle** bilgisayardan bir veya birden çok PDF seçer. Yanındaki alana arXiv numarası
(`1706.03762`) veya bağlantısı (`https://arxiv.org/abs/1706.03762`) yazıp **arXiv'den indir**e basınca makale
indirilir ve `Başlık (Yazar et al., Yıl).pdf` adıyla eklenir. Dosyalar `sources/` klasörüne yazılır, izleyici sırayla işler.

Aynı sayfa her PDF'in durumunu gösterir: sırada, işleniyor, tekrar denenecek, başarısız (hata nedeni ve
**Tekrar dene**) veya hazır (**Dinle**). Her dosyanın **Adımlar** çizelgesi 11 adımlık hattı gösterir: biten
adımlar süresiyle, süren adım kullandığı modelle (ör. Yerel özet `qwen3:1.7b`, Seslendirme `Kokoro-82M`,
Kelime hizalama `wav2vec2`) ve GPU/CPU bilgisiyle, durduğu adım kırmızı. Sayfa kendiliğinden yenilenir.
Kaynaklarım sekmesi yalnızca yerel modda ve Strudy'nin çalıştığı bilgisayardan görünür.

Claude gibi dış uygulamalar MCP ile bağlanıp kayıt açabilir, oynatabilir, uygulamada kart gösterebilir ve
arXiv'den makale ekleyebilir. Ayrıntı: [DEPLOY.md](DEPLOY.md#dış-uygulamalar-mcp).

arXiv'deki her makalenin kendi lisansı vardır; sonuç mesajındaki bağlantı makalenin arXiv sayfasını açar.
Yerelde okumak ve dinlemek için indirmek serbesttir. Üretilen özet, ses veya videoyu başkalarıyla
paylaşacaksan makalenin lisansının buna izin verdiğini kontrol et (ör. CC BY izin verir, arXiv'in varsayılan
lisansı yeniden dağıtıma izin vermez).

## Uygulama ve yayın

Arayüz `reader/app` altındaki React Native uygulamasıdır (iOS, Android, web). Web derlemesi varsa
`reader\serve.py` onu açar, eski `/reader/player/...` bağlantıları uygulamadaki karşılıklarına yönlendirilir.
Kurulum: [app/README.md](app/README.md). Hazır çıktıları Docker ile bir sunucuda yayınlamak için: [DEPLOY.md](DEPLOY.md).

## Yerel otomatik üretim

[Thinking, Fast and Slow kitabının özetini oku ve dinle](http://127.0.0.1:8766/listen?id=whole) · [Kapsam deneyi ve yöntem](research/topic_summary.md)

**Kapsamlı özet** her alt bölümün ana fikrini, koşullarını ve sonuçlarını kontrol ederek uzar. **Özeti oku** bu görünümle açılır. Kısa ve geniş özetler ayrıca seçilebilir. Kitap kartı girişten sonuca kadar tek bir ses kaydı açar. **Bölüme git** ile başlık seçebilir, **En baştan** ile girişe dönebilirsin. Bölümlerin sonunda otomatik devam etmek için dinleme biçimini **Kesintisiz** olarak bırak. Ek okuma notları ve PDF bağlantıları metinde yer alır. Ekler ayrıca dinlenebilir.

[Kütüphaneyi aç](http://127.0.0.1:8766/) · [Derin dinlemeyi dene](http://127.0.0.1:8766/listen?id=p09_huang2024&edition=deep) · [Araştırma ve deney sonuçları](research/local_production.md)

Kütüphanede **Yerel üretim açık** yazıyorsa İngilizce, metin katmanı olan PDF’yi proje kökündeki **sources** klasörüne kopyala. Görünmüyorsa **scripts\auto-produce.cmd** dosyasını çalıştır. Bu komut varsa açık sunucuyu kullanır, yoksa yalnızca bu bilgisayardan erişilen oynatıcıyı başlatır. Kütüphane sayfası açıkken kendini yeniler.

İzleyici dosyanın boyutu ve değiştirilme tarihi iki tarama boyunca sabit kalınca yerel modellerle çalışır. Önce metin ve sayfa konumları, ardından kısa ve geniş özet, çalışma soruları, tam ses, özet sesi, video ve pasajlar hazırlanır. Denetimden geçen dizin yayımlanır. Daha önce işlenmiş bir PDF aynı adla değiştirilirse önceki kayıt başarılı değişim sonrasında `output/.previous` altında kalır. Aynı içeriğe sahip aynı adlı dosya yeniden üretilmez.

Makine açık kalmalı. **scripts\stop-production.cmd** açık işi bitirip izlemeyi kapatır. Windows başlangıcına servis kurulmaz. Yeniden başlatma sonrasında **scripts\auto-produce.cmd** ile izlemeyi açabilirsin. İzleyici çalışırken aynı klasör için ikinci bir toplu üretim başlatma. Proje OneDrive altında ise eşitleme Windows ve OneDrive ayarlarına bağlıdır.

**Derin dinle** kısa kaydı korur, ana metinden ek pasajları araya yerleştirir. Uygun ek pasaj bulunamazsa yalnızca **Akıcı dinle** bağlantısı görünür. **Kayıt dışındaki alıntılar** içinde sayı veya koşul filtresiyle ara, varsa tam sesten dinle veya PDF’yi aç. **Hatırlama molası** her pasaj bitince bir boşluk doldurma sorusu gösterir. **Ayarlar** içinden uzun duraklamadan sonra cümle başına dönmeyi açabilirsin.

## Tüm kütüphaneyi üret

[Akıcı dinlemeyi dene](http://127.0.0.1:8766/listen?id=p03_vaswani2017) · [Yeniden doğrulama ve dinleme ölçümleri](research/completion.md)

**Akıcı dinle** artık otomatik kısa özetin tüm cümlelerini kaynak sırasına ve sonuç bölümüne göre düzenler. Ek bağlam cümleleri de seslendirilir. [Q, K ve V matrislerinin anlatıldığı konumu aç](http://127.0.0.1:8766/listen?id=p03_vaswani2017&t=134.39). Bağlantıda `t` saniye cinsinden başlangıç konumudur.

**Geniş özeti oku** seçildiğinde kısa özetin dışındaki ölçümler, koşullar ve örnekler de görünür. Yerel modeller yeni alıntılardan sonra eşleşmeyi tekrar ölçer. **Kapsam** sekmesi taranan adayların ilk ve son durumunu, varsa incelenmesi gereken alıntıları gösterir. Özetin her önemli bilgiyi taşıdığı garanti edilemez.

**Akıcı dinle** seçilmiş İngilizce pasajları cümle cümle vurgular. Bir cümleye dokunarak oradan başla. Sayfa numarası kaynak paragrafını açar. **PDF’de göster** ilgili satırlara ve varsa tam ses kaydındaki konuma gider. Alttaki menüden cümle tekrarını, cümle veya pasaj sonunda durmayı seçebilirsin. **Ayarlar** altında sonraki kayda otomatik geçiş bulunur. İşaretler ve konumlar bu tarayıcıda saklanır. Boşluk oynatır veya durdurur, yön tuşları cümle değiştirir, B işaretler, R tekrarlar.

Tam metin ve kısa özet oynatıcısında **Ayarlar → Dinleme biçimi** cümle tekrarı ve cümlede durma seçeneklerini açar. **Yeri işaretle** ile cümle başını kaydet. İki sesin işaretleri ayrıdır.

[Kütüphane](http://127.0.0.1:8766/) sayfasında başlığa veya yazara göre ara. **Özeti oku** kısa metni, geniş özeti ve kapsamı açar. **Özet** ve **Tam ses** kayıtları sayfadan ayrılmadan dinletir. **MP4** kelime vurgulu videoyu açar. Başlığa tıklayarak PDF ve sesin birlikte ilerlediği oynatıcıya geçebilirsin.

**scripts\produce-all.cmd** yeni PDF’ler dahil tüm kayıtları tarar. Her kayıt için yerel özet, çalışma kartları, kısa özet sesi, ana ses ve 1080p video arar. Hazır dosyaları tekrar üretmeden eksikleri tamamlar. Yerel model, ses ve görüntü araçlarının kurulu olması gerekir. Ollama kapalıysa üretken aşama eksik gösterilir. Başlatıcı, yerel yöntemle üretilmiş bir özet hazır olmadan tam başarı bildirmez.

| Komut | İşlev |
|---|---|
| `.\scripts\produce-all.cmd` | Akıcı dinleme dahil eksik dosyaları üretir, doğrular ve kütüphaneyi günceller. |
| `.\scripts\produce-all.cmd --cpu` | Ses, hizalama ve video kodlamasını işlemcide yapar. |
| `.\scripts\produce-all.cmd --inbox` | İzleyici kapalıyken yeni ve değişen PDF’leri bir kez işler. |
| `.\scripts\produce-all.cmd --verify --gate` | Dosyaları, kaynakları ve duraklamaları denetler. Her kayıt için checks.json yazar. |
| `.\scripts\produce-all.cmd --verify` | Ses, MP4, pasaj zamanları ve kaynak bağlantılarını denetler. Kütüphane dizinini ve dinleme listesini yeniler. |
| `.\scripts\watch-summaries.cmd` | Yalnızca yeni ve değişen makalelerin özetini hazırlar. |

Sunucu açık değilse proje kökünde çalıştır.

```powershell
& "$env:USERPROFILE\.strudy\main\Scripts\python.exe" reader\serve.py --port 8766
```

Kütüphanesi hazır bir belgenin yalnızca pasajlarını yeniden denetlemek için `reader\listen.py --verify --only p03_vaswani2017` betiğini ana ortamın Python'u ile çalıştır. Aynı komutta `--verify` çıkarılırsa eksik veya eski pasajlar üretilir. Tek başına çalışan betik varsayılan olarak işlemciyi kullanır. `--gpu` yerel GPU kuyruğuna girer. Güncel sesler `output/updated/listening.json` içinde listelenir.

Kütüphane tamamen otomatik özetleri açar. Düzenlenmiş kısa özeti olan belgelerde `summary.local.json` ve `summary.local.m4a` ayrı üretilir. **Düzenlenmiş sürümü aç** düğmesiyle önceki metne dönülebilir. İki sesin dinleme konumu ayrı tutulur.

[Dinleme kontrolünde](http://127.0.0.1:8766/output/updated/quality.html) belge adını açıp süreye basarak işaretlenen parçayı dinle. **Ses tanımanın duyduğu** ile kaynak metni karşılaştırabilirsin. Öncelikle tekrar, metin farkı ve zaman eşleşmesi uyarılarına bak. Özel adlar, teknik terimler ve kısaltmalar ses tanımayı yanıltabilir.

Kapsamlı özette `scripts\produce-all.cmd` her üretimden sonra son ses dosyalarını denetler. `reader/voice_repair.py` uyarı alan cümleler için farklı okunuş ve hızları yerel Kokoro ile dener. Wav2Vec2 her denemeyi beklenen metni görmeden yazıya döker. Sistem sıkıştırmayı ve kitap birleştirmesini tamamladıktan sonra sesleri tekrar denetler. Birleşik dosya değişirse tüm bölümler yeniden kontrol edilir. En fazla üç turda, yeni uyarı oluşturmadan önceki uyarıları azaltan sürüm kaydedilir. Eksik son veya tekrar kalırsa üretim durur. Çözülemeyen diğer uyarılar raporda kalır.

[Tekrar denetlenen seslerde](http://127.0.0.1:8766/output/updated/quality.html#yeniden-dinle) okunuşu, PDF alıntısını ve tanınan metni karşılaştırabilirsin. Okunuşta sayı ve birimler açılabilir. Ekrandaki alıntılar ve kaynak bağlantıları korunur. `scripts\produce-all.cmd --verify --gate` sesi değiştirmeden mevcut sürümü kontrol eder. Karşılaştırma için `reader/research/audio_evidence.py --all` tüm parçaları önbelleksiz dinler ve ayrıca soru kümesini ölçer. Üretim aşaması soru kümesini kullanmaz.

Yeni toplu üretimde Kokoro `af_heart` sesi kullanılır. Daha önce tamamlanmış ana kaydın motoru ve sesi korunur. Wav2Vec2 kelime zamanlarını çıkarır, metni karşılaştırır ve belirgin hata görülen parçalar yeniden denenir. İsimler, formüller ve farklı dillerdeki örnekler kontrol gerektirebilir. MP4, varsayılan oynatıcı gibi kaynakçayı ve metin içi atıfları atlar. Zamanları ana kayda göre daha kısa olabilir. Seslendirme için ayrıştırıcının okuma metni kullanılır. Örneğin tablo hücreleri PDF’de incelenir.

Üretim kesilirse aynı komut yeniden çalıştırılabilir. Model ve ses parçası önbelleği `%USERPROFILE%\.strudy` altındadır. Ağır model işleri için GPU sırası süreç kapandığında serbest kalır. Doğrulama, dosya sürelerini ve video boyutunu kontrol eder. Başlangıçtan, ortadan ve sona yakın konumdan ses ve görüntü örnekleri çözer. Okumanın hatasız olduğunu kanıtlamaz.

## Kurulum (bir kez)
```powershell
powershell -ExecutionPolicy Bypass -File scripts/setup.ps1
```
Ortamlar `%USERPROFILE%\.strudy` altına kurulur (OneDrive dışında), modeller ilk kullanımda iner.

## Kullanım
Proje klasöründe, ana ortamın Python'u ile:
```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
& $py reader\build.py --samples                                   # ses örnekleri: output\samples\index.html
& $py reader\build.py --chapter ch01 --engine ming --voice UK_George
& $py reader\build.py --chapter ch01 --video                     # + output\ch01\ch01.mp4
& $py reader\video.py ch01 --speed 1.25                          # 1.25x hızlı video
& $py reader\build.py --all --engine ming --voice UK_George --video
& $py reader\serve.py --open                                     # oynatıcı: http://localhost:8765/read
```
Bölüm kimlikleri `output\chapters.json` içindedir: `introduction`, `ch01` … `ch38`, `conclusions`,
`appendixa`, `appendixb`.

## Okuma ve çalışma

[Oynatıcıyı aç](http://127.0.0.1:8765/read?id=p03_vaswani2017) · [Önceki kayıtları aç](http://127.0.0.1:8765/read?original=1&id=p03_vaswani2017) · [İlk inceleme ve dinleme deneyi](research/README.md)

- **PDF sayfası** özgün düzeni gösterir. **Akıcı metin** seçilebilir, yazı boyutu ayarlanabilir. Ses zamanına bağlı bir kelimeye tıklamak o noktadan dinlemeyi başlatır. Tabloların yerleşimi ve karmaşık formüller için PDF görünümünü kullan.
- **Takip et** kapalıysa sayfalar ses konumunu değiştirmeden gezilir. **Okunan yere dön** takibi yeniden açar. **Yalnız ses** sayfayı gizler. Hız ve dinleme konumu her kitap ve makale için bu tarayıcıda saklanır.
- **Özeti oku** her cümlenin altında kaynak paragraflarını açar. Sayfa düğmeleri ilgili yeri vurgular. Ses zamanı bulunan yerlerde **Metinde dinle** görünür. **Özeti dinle** yalnızca seslendirilmiş özetlerde çıkar. `O` ile geçiş yapabilir, `Enter` ile seçilen kaynağa dönebilirsin.
- **Çalış** sesi durdurur ve yerel modelin sorusunu ya da boşluk doldurma kartını gösterir. Yanıtı açınca özgün cümleyi ve sayfayı kontrol et. Tekrar işaretlediklerin sonraki turda öne alınır. Ayarlardan bölüm sonunda bir soru sorulmasını açabilirsin. Yanıtlar kişisel değerlendirmedir.
- **Ses düzeyini dengele** ölçülen parçaları oynatma sırasında en fazla −24 LUFS düzeyine kısar. Dosyayı değiştirmez. Yeni kayıtlar kodlama sırasında −20 LUFS hedefine ve en çok −1 dBTP tepe değerine göre hazırlanır. Tepe sınırı önceliklidir.

## PDF’den otomatik özet

**scripts\watch-summaries.cmd** dosyasına çift tıkla ve pencereyi açık tut. Metin katmanı olan İngilizce makaleleri `sources` klasörüne koy. Hazır mesajı gelince açık oynatıcıyı yenile. Özet yazmana, dosyayı belirli bir kalıba göre adlandırmana veya kaynak paragrafı seçmene gerek yok.

Bir defada bütün kütüphaneyi işlemek için **scripts\summarize.cmd** dosyasına çift tıkla. Yeni makaleler önce işlenir. Kalan kitap bölümleri ve makaleler için güncel sonuçlar atlanır. Biten yeni dosyalar kütüphaneye eklenir.

**Özeti oku → Kısa özet** ana fikirleri gösterir. **Geniş özet** bölüm sırasıyla ek ayrıntıları, soruları ve kontrolü geçen kısaltmaları ekler. Her kısaltmanın altından özgün alıntıyı açabilirsin. **Kapsam** hangi bölümlerin bağlantılı olduğunu, hangi ifadelerin yalnızca benzediğini ve nerede PDF’ye bakmak gerektiğini gösterir. **Çalış** açık uçlu soruları ve boşluk doldurma kartlarını kaynaklarıyla sunar. [Araştırma, deney ve sınırlamalar](research/coverage.md)

```powershell
.\scripts\summarize.cmd --watch                            # yeni ve değişen makaleleri izle
.\scripts\summarize.cmd --chapter p04_bayram2025           # tek makale
.\scripts\summarize.cmd --library --encoders-only          # yalnızca yerel cümle seçimi ve kapsam
.\scripts\summarize.cmd --papers --local                   # makalelere soru ve kısaltma da ekle
```

İzleme komutunu açık tuttuğun sürece PDF klasörü üç saniyede bir kontrol edilir. Dosya boyutu ve değiştirilme tarihi iki taramada aynı kalınca işlem başlar. Hata veren dosya değişince veya izlemeyi yeniden başlatınca tekrar denenir. `Ctrl+C` izlemeyi sonlandırır. Arka planda kalıcı bir hizmet kurulmaz. Dosya adı kimliği belirler. Ad değişirse yeni bir kayıt oluşur. Düzenlenmiş bir özetin kaynak konumları artık PDF ile uyuşmuyorsa işlem o dosya için durur.

### Yerel modelleri ilk kez hazırlama

Bu bilgisayarda kurulum yapıldı. Yeni makinede önce yukarıdaki ana Python ortamını kur. Tam özellikler için [Ollama](https://ollama.com/download) çalışıyor olmalı. İlk komut yalnızca model ağırlıklarını ve ilgili dosyaları indirir. `--check` çevrimdışı doğrulama yapar. Yalnızca cümle seçimi için kurulumda ve özet komutunda `--encoders-only` kullanabilirsin.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
& $py reader\setup_summary.py
& $py reader\setup_summary.py --check
```

Özetleme sırasında kodlayıcılar yerel önbellekten yüklenir. Üretim için yalnızca bu bilgisayardaki Ollama sunucusuna bağlanılır. Qwen kullanılamazsa MiniLM ile bölüm seçimi, alıntılar ve boşluk doldurma devam eder. Ollama hazır olduğunda tek seferlik komutu yeniden çalıştır. Farklı bir kurulu yerel model için `--local --model <ad>` kullan. Kurulum komutu dışındaki normal özet akışı model indirmez.

Özetleme, çıkarılmış İngilizce metne göre ayarlı. Tarama görüntülerinde OCR, her formülün çözümü ve her tablo hücresinin yorumlanması bu akışa dahil değil. Türkçe arayüz korunur, alıntılar belgenin dilinde kalır. Qwen soruları ve kısaltmaları İngilizce üretir.

## Ayrı sürüm ve ses

`scripts\summarize.cmd` işlemcide çalışır ve sonuçları `output/updated` altına yazar. Oynatıcı bu klasörün `library.json` dizinini öncelikli kullanır. `?original=1` eski sürümü açar. Önceden düzenlenmiş veya ses zamanları eklenmiş kısa özetler korunur. Üretilmiş eski alıntı özetleri ilk değişiklikte `summary.baseline.json` olarak saklanır. `--force` kapsamı yeniden hesaplar, düzenlenmiş kısa özeti korur.

Ana kayıtla birlikte kaynaklı özeti oluşturmak ve ayrıca kısa özeti seslendirmek için aşağıdaki komutlar kullanılabilir. Ses üretimi mevcut TTS ve hizalama ortamlarını gerektirir. Aynı çıktı dizininde ana kayıt varsa özet onun sesini kullanır. Geniş özet okuma içindir.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
$env:STRUDY_OUTPUT = Join-Path (Get-Location) 'output\updated'
& $py reader\build.py --chapter p03_vaswani2017 --engine voxcpm --voice mix01_desc --summary
& $py reader\summarize.py --chapter p03_vaswani2017 --local --audio --engine kokoro --voice af_heart
& $py reader\library.py --levels
& $py -m unittest discover -s reader/tests -v
& $py reader\research\coverage_experiment.py
Remove-Item Env:STRUDY_OUTPUT
```

Eski seçenekler de kullanılabilir. `--extractive` kurala dayalı alıntı seçer. `--draft` tek kaynağın elle düzenlenmiş `[P12]` etiketli metnini alır. Tek başına `--model` önceki tam metin istemini seçer. Bu yöntemler sonrasında bölüm raporunu yenilemek için aynı kaynakta `--local` çalıştır.


Kaynak eşleşmesi tek başına iddianın doğruluğunu kanıtlamaz. Sayısal kontrol, rakamla yazılmış değerlerin seçilen alıntılarda bulunmasını sınar. Çelişki taraması belirgin görev, veri kümesi ve ölçüt adı olan örüntülerle sınırlıdır. Farklı deney koşulları farklı sonuçları açıklayabilir. Eksik sayı veya tek taraflı aktarılan bir uyuşmazlık varsa seslendirme durur. Tablo yalnızca kaynak olarak kalabilir. İnceleme işaretleri, özellikle Türkçe özel adlarda ve İngilizce dışındaki örneklerde, dinleme kontrolü gerektirir.


## Nasıl çalışır
1. `extract.py`: pypdfium2 ile sayfa görüntülerini ve kelime kutularını çıkarır; bölümleri içindekiler tablosundan bulur.
2. `textprep.py`: sayıları ve sembolleri okunur hale getirir (`17 × 24` → "seventeen times twenty-four") ve metni cümle gruplarına böler.
3. `engines/worker.py`: her TTS motoru kendi sanal ortamında çalışır. Üretilen parçalar önbelleğe alınır; işlem yarıda kalırsa kaldığı yerden devam eder.
4. `align.py` wav2vec2 CTC ile kelime zamanlarını çıkarır. `quality.py` karakter düzenleme uzaklığını referans uzunluğuna bölerek CER hesaplar. Tekrar üretim için mevcut %12 eşiği eski benzerlik ölçüsüne (`sequence_error`) uygulanır. Hizalanamayan parçalar da yeniden denenir.
5. `build.py`: parçaları birleştirir, sesi normalize eder ve `audio.m4a` ile `book.json` dosyalarını yazar. Her parçanın kalite raporu `qc.json` dosyasına gider.
6. `video.py`: kareleri doğrudan ffmpeg'e aktarır (NVENC varsa onu kullanır).

## Animasyonlu dersler (Apple Silicon)

Metin katmanlı PDF için varsayılan anlatım dili belgenin kendi dilidir.
Ana Python ortamında Pillow, NumPy, soundfile, lingua-language-detector, resvg-py, defusedxml ve pypdfium2, ayrıca FFmpeg ve Ollama'da yüklü
yerel bir `STRUDY_TEXT_MODEL` gerekir. Ses için ayrı MLX ortamını bir kez hazırla.

```bash
uv venv --python 3.12 ~/.strudy/vox-mlx
uv pip install --python ~/.strudy/vox-mlx/bin/python mlx-audio==0.6.12 soundfile
hf download mlx-community/VoxCPM2-4bit
python reader/illustrated.py sources/p03_vaswani2017.pdf
python reader/serve.py
```

Güncel web derlemesinde kütüphaneyi yenile. Alternatif MLX Python yolunu `--python`
ile belirt. Komut her PDF için içerik özetinden bir kimlik üretir. Aynı dosyanın
yeniden işlenmesi ilgili dersi günceller. Çıktı `output/updated/illustrated/`
altında tutulur. Yayın modunda bu klasör sunulmaz.

Uzun ders PDF metnini işler. Kaynakça seslendirilmez. Model açıklamaları,
deney koşullarını ve ölçülen sonuçları ayırır. Sonuçlar kapanıştan önce anlatılır.
Her grup kendi içindeki sırayı korur. Sonuç içermeyen metnin sırası değişmez.
Modelden bölüm duyurusu yapmadan önceki düşünceyi sürdürmesi istenir.
Taslak kaynak ve önceki konuşma ile karşılaştırılır. Denetimden geçmeyen parça
yeniden denenir, sorun sürerse işlem durur.
Model her parçayı önceki anlatım ve açılış sorusuyla birlikte görür. Anlatım,
sahne türleri ve etiketler belge dilinde hazırlanıp `source.json` dosyasına yazılır.
Farklı bir hedef dil seçildiğinde çeviri bu aşamadan sonra, ses ve video üretiminden
önce yapılır. Sayısal ifadeler paragraf bazında karşılaştırılır. Model başlık, etiket ve konuşma çevirisini denetler. Aynı dilin bölgesel
kodları eşdeğer sayılır. Dil algılama hatalarını `--source-language` ile düzelt.
Türkçe anlatımda `--rehearse` seçeneğiyle yerel model konuşmayı önceki ve
sonraki paragrafla birlikte yeniden kurar. Çok benzeyen komşu paragraflarda
modelin tekrar olarak işaretlediği ifadeler elenir. Kesin metin karşılaştırması
gerektiğinde kaynak ve hazırlanan konuşma metnini ayrıca incele.

Uzun Türkçe derste model, ses ve çizimlerden önce her parça için gerekli ön bilgiyi,
örneği, işlemi ve gözlenebilir sonucu planlar. Gerekli gördüğü yerlerde kısa bir
açıklama ekler ve ikinci geçişte gözden geçirir. Ana metin korunur. Her paragrafın
üç ekranı aynı konuşmaya bağlanır. `--no-primer` bu adımı kapatır. Üretilen
örneklerdeki hesapları ve benzetmeleri ayrıca denetle.

Türkçede varsayılan kadın sesi `--narrator v0` ham kaydı korur. Her paragrafın
bütün ses örnekleri bölüm WAV dosyasında aynı sırada ve aynı düzeyde kalır. Yalnızca ayrı
kayıtların arasına sessizlik eklenir. MP4'e aktarılırken ses AAC'ye kodlanır.
Kayıpsız ses için `render` klasöründeki bölüm WAV dosyaları kullanılabilir.
`--narrator v2` farklı bir kadın sesidir. Bu profilde konuşma hızı, perde
ve sessiz aralıklar otomatik ayarlanır. Her iki profilde de görsel geçişler
yakındaki duraklara göre ayarlanır. Adım zamanları tahminidir.

Varsayılan `--visuals auto` seçimi Türkçe anlatımda kuruluysa Manim CE'yi, diğer
durumlarda SVG'yi kullanır. Manim için yerel `qwen3-coder-next` kuruluysa o seçilir.
Bulunamazsa metin modeli kullanılır. Otomatik model indirilmez. Türkçe
çizimler çalışma klasöründeki `boards.zip` dosyasına da kaydedilir.

`--visuals svg` modunda Türkçe anlatım için üç aşamalı, konuşmayla
eşleştirilmiş çizimler hazırlanır. Diğer dillerde katmanlı SVG denetimi kullanılır.
`--visuals basic` yerleşik şemaları seçer. Türkçe için `--visuals manim`
ek olarak yerel modelden hareket planı alır. Model seçimini `--motion-model`
ile değiştirebilirsin. Modelin ürettiği Python çalıştırılmaz. Sahne türü, etiketler
ve nesneler arası bağlantılar denetlenir. Uygun bir plan alınamazsa ilgili sahne
SVG olarak kalır. Oynatıcıda adım düğmeleri tahmini konuşma konumuna gider.

Manim CE için macOS'ta `brew install cairo pango pkgconf` ve ana Python ortamında
`uv pip install manim==0.22.1` kullan. Alternatif olarak sistem bağımlılıklarından
sonra `STRUDY_MANIM=1 bash scripts/setup-mac.sh` çalıştır.

Model ve PDF metin çıkarımı özellikle formülleri, görselleri ve tabloları yanlış
yorumlayabilir. Animasyonlar şematiktir. Her ayrıntının aktarıldığını doğrulamak
için metni özgün belgeyle karşılaştır.

```bash
python reader/illustrated.py sources/p03_vaswani2017.pdf --target-language tr --rehearse --visuals manim
python reader/illustrated.py sources/p03_vaswani2017.pdf --script-only
python reader/illustrated.py sources/p03_vaswani2017.pdf --short-tr
```

`--script-only` ile ses veya video üretilmez. Yazdırılan çıktı klasöründeki
`parts.json` dosyasını kullanan `python reader/narrative_compare.py KLASÖR 0 1 2`
komutu seçilen parçaları doğrudan Türkçe ve İngilizce taslak üzerinden Türkçe
üretir. Aynı model iki farklı sırayla puanlar. Sonuçlar yerel
`language-comparison.json` dosyasına kaydedilir. Bu deney sesi değerlendirmez.

`--short-tr` ayrı bir beş sahnelik Türkçe önizlemedir. En fazla 40 sayfanın
ilk 780 karakterinden örnekler seçer.

Türkçe videoyu oluşturduktan sonra `python reader/lecture_audit.py KLASÖR`
komutuna üretim klasörünü ver. `voice-audit.json` içinde ham ve işlenmiş
kayıtların tahmini perde, ses düzeyi ve hız dağılımlarını karşılaştırabilirsin.
Bölüm sınırındaki perde farkı, komşu paragrafların ortanca frekanslarından
yarım ses cinsinden hesaplanır. Bu ölçüm dinleme kalitesini tek başına göstermez.

İsteğe bağlı ses denetimi için ana ortamda PyTorch ve Transformers ile yerel Whisper
ağırlıkları gerekir. Aşağıdaki komut son MP4'ü çözer ve bölüm metinlerini tekrar
tanıtır. Karakter hata oranı %15'i geçen parçaları listeler ve 1 ile çıkar.
Sayıların rakamla yazılması gibi biçim farkları da uyarı oluşturabilir.

```bash
hf download openai/whisper-large-v3-turbo
PYTORCH_ENABLE_MPS_FALLBACK=1 python reader/illustrated_check.py output/updated/illustrated/full_*
```

### Özgün slaytları seslendirme

### Konuşmacı notlarıyla sunum

```sh
python reader/illustrated.py Sunum.pdf --slides --speaker-notes Konusmaci-Notlari.pdf --narrator v0
```

Her slayt için aynı sırada bir not sayfası ver. İki PDF'nin de metin katmanı
olmalı. Önce senaryoyu incelemek için `--script-only` ekle. İki dosyanın
içeriği birlikte önbellek anahtarını belirler.

Numaralı ve süreli notlarda sayfa numarası ve başlık kontrol edilir.
Başlık, sahne yönergesi, konuşma, soru, yanıt ve terimler farklı yazı
boyutlarıyla ayrılmışsa ana konuşma korunur. Yerel model, örneklerin
gerekçelerini ve terim açıklamalarını ilgili cümlelerin arasına yerleştirir.
İkinci denetim tekrarları ve kaynağa uymayan ekleri ayıklar. Biçimi
tanınmayan notlarda model, sayfadaki metinden anlatımı yeniden yazar.
Özellikle sayıların, tablo sütunlarının ve hareket talimatlarının anlatıma
nasıl yansıdığını kontrol et. PDF yalnızca kaydedilmiş görünümü içerir.

`python reader/illustrated.py Sunum.pdf --slides --narrator v0` metin katmanı
bulunan Türkçe bir sunumu sayfa sırasını koruyarak seslendirir. Her sayfanın
özgün görüntüsü ve denklemleri korunur. Slaytlar PDF'den 1920×1080 çizilir.
Strudy'de isteğe bağlı altyazılar görüntünün altında kısa gruplar halinde görünür.
Türkçe v0 slayt sesinde düşük frekanslı uğultuyu azaltmak için 119 Hz
yüksek geçiren filtre uygulanır. 415 Hz çevresi 2,75 dB azaltılır, 3.050 Hz
çevresi 1,65 dB yükseltilir. Ham WAV ve hizalama için kullanılan kayıt korunur.
Slayt videosu ve M4A için FFmpeg EBU R128 ölçümüne göre her kayda tek bir
sabit kazanç uygulanır. Hedef −21 LUFS, tepe sınırı kodlama öncesi −2 dBTP,
azami artış 8 dB'dir. Ölçülemeyecek kadar kısa veya sessiz kayıtlar korunur.
`render` içindeki `*.mix.wav` dosyaları bu sesi, `.wav.list` ise değişmemiş
bölüm kayıtlarını verir. Zamanlar ve konuşma hızı değişmez.

Metin ve görsel inceleme bir anlatım parçası için slaytta güvenilir bir
hedef bulamazsa yerel model o bölümü açıklayan bir şema tasarlar. Ardışık
parçalar aynı sayfada tek animasyonu paylaşabilir. Model, konuya göre
hareket türünü ve adımları seçer. Örneğin bir fizik problemi için yükseklik
ve ivme, bir metin taraması için örnek metin ve seçilecek sözcük gerekir.
`slide_motion.py` planı kaynakla karşılaştırır ve alanları denetler.
`motion_canvas.py` yalnız tanımlı işlemleri çizer. Model kodu çalıştırılmaz.
`motion-audit` modelin denetimini, `motion-revision` düzeltilmiş planları
saklar. İsteğe bağlı `motion-feedback/<anahtar>.json` dosyasında bir editör
yönergesi veya yalnızca doğrulanmış bağlamı içeren `{"evidence": "..."}`
bulunabilir. Anahtar, plan girdisinin UTF-8 JSON özetidir (SHA-256).
Şema sırasında `focusTrack` içindeki `focus` boş kalır. `diagram` başlığı,
`animation` türü, `interval` sahnenin normalize edilmiş zaman aralığını,
`highlight` aralığın başlangıcındaki satır etiketini verir. Adım zamanları
konuşma parçalarına ve bulunabilen terimlere bağlanır. Aradaki hareketler
bu zamanlara göre hesaplanır. Özgün PDF vurguları ve üretilen şemaları
ayrı say. Şemalardaki sayıları ve işlem sırasını kaynakla karşılaştır.

Modelin seçtiği sözler PDF içinde
bulunursa üzerleri işaretlenir. Bu mod başlık ve gövdeyi satır düzeninden
tahmin eder. Metin çıkarımında kaybolan matematik işaretlerini ve tablolardaki
satır ilişkilerini özellikle kontrol et. Yalnızca taslak için `--script-only` ekle.

Video hazırlanırken yerel model, tüm sunumu ve son konuşma metnini ikinci
kez değerlendirir. İlk satır seçimlerini görmeden her konuşma parçasına o
sayfadan bir satır seçer. Eşleşme bulamazsa `-1` verebilir. İki seçim
ayrıştığında metin, sayısal değerler, işlem ve PDF yerleşimi kontrol edilir.
Belirsiz kalan parçalar için görüntü okuyabilen yerel Ollama modeli önce
slaydın 1920×1080 görüntüsünden alıntı yapar. Sonra görüntü, alıntı ve
PDF konumlarını birlikte değerlendirerek gerçek satır kimliğini önerir.
İlk iki okumada doğrulanamayan yerlerde model, görüntüyü PDF'deki
karakterlerin gerçek konumlarıyla yeniden karşılaştırır. Bölünmüş formüller,
matris hücreleri ve ilişkili kavramlar ayrı değerlendirilir.
Somut bir dayanak bulunamazsa `focusTrack`
içinde boş bir `focus` önceki işareti kaldırır. Tek bir sütundaki çarpım
doğrulanabiliyorsa işaret, söylenen sayılarla ilgili hücrelere geçer.
Sonuçlar `focus-review/` ve `focus-vision/report-*.json` altında saklanır.
Görsel eşleşme sayısı doğruluk ölçüsü değildir. Özellikle benzer satırlarda
model yanlış seçim yapabilir. Bu işlem model ağırlıklarını değiştirmez.

Slayt yazarı her çağrıda tüm PDF metnini, varsa tam taslağı, o ana kadarki
konuşmanın tamamını ve odaktaki sayfayı alır. Ardından yerel görsel model,
ilgili slayt ve anlatımından öğrencinin gözden kaçırabileceği bir çıkarım
taslağı hazırlar. Bu taslak İngilizce yazılır, model görseli yeniden okuyup
Türkçe açıklamayı oluşturur. Uygun bulunursa açıklama asıl paragraflar
korunarak eklenir. Taslağı ve yorumu teknik doğruluk açısından gözden geçir.
Bu aşama ve görsel eşleme için görüntü destekleyen yerel model gerekir. Modelin
bildirdiği bağlam kapasitesi güvenli girdi tahminini karşılamazsa işlem
açıklayıcı hatayla durur. Konsoldaki `context` satırı işlenen girdi token
sayısını ve istenen pencereyi gösterir. Anlatımda gereksiz soru ve bölüm
duyuruları saptanırsa modele düzeltme verilir. Bu kontrol fiziksel doğruluğu
veya sayısal eşleşmeyi tek başına kanıtlamaz.

Yoğun sayısal tablolarda (en az üç ardışık satırda beşer sayısal değer)
her satır için ayrı bir konuşma üretilir. Sayı dizisi tutmazsa önce ilgili
satır yeniden istenir. Gerekirse model hücreler arasındaki sözleri üretir
ve program sayıları kaynaktaki sırayla yerleştirir. Bu yöntem düz metne
aktarılan PDF sütunlarının sırasına bağlıdır. Model, konuşma cümlesi için
o sayfadaki numaralı satırlar arasından seçim yapar. Satır devamları, matematik
ifadeleri ve tablo değerleri PDF konumlarından gruplanır. Yalnız ilk ortak
sözcüğe göre seçim yapılmaz. Türkçe slaytlarda `python reader/models.py` ile kurulan
`ceyda/wav2vec2-base-760-turkish` modeli, son PCM kaydını Türkçe okuyuşla
CTC üzerinden hizalar. Kelime başlangıç ve bitişleri 20 ms aralıklı ses
karelerinden çıkarılır. Bunlar model ölçümüdür, özellikle kısaltma ve
sembollerde gerçek ses sınırlarıyla farklılık gösterebilir.

`lesson.json` içinde her satırın `wordTrack` alanında `start` ve `end` satır
başlangıcına göre saniye, `index` boşlukla ayrılmış kelime sırası, `offset`
metin içindeki karakter konumudur. Vurgu ve altyazılar aynı saatten üretilir.
Akustik hizalama yapılamazsa işlem durur. Hatalı PDF satır sırası veya
yanlış kavram seçimi yine görsel denetim gerektirebilir.
