# PDF Sesli Okuyucu

PDF'i yerelde seslendirir. O an okunan kelimeyi PDF sayfasının üstünde vurgular; tarayıcıda
hızı ayarlanabilir oynatıcı ve bölüm başına 1080p MP4 üretir.

## Uygulama ve yayın

Yeni arayüz `reader/app` altındaki React Native uygulamasıdır (iOS, Android, web). Web derlemesi varsa
`reader\serve.py` onu http://localhost:8765/ adresinde açar, eski oynatıcı `/reader/player/` altında kalır.
Kurulum: [app/README.md](app/README.md). Hazır çıktıları Docker ile bir sunucuda yayınlamak için: [DEPLOY.md](DEPLOY.md).

## Yerel otomatik üretim

[Thinking, Fast and Slow kitabının özetini oku ve dinle](http://127.0.0.1:8766/reader/player/listen.html?id=whole) · [Kapsam deneyi ve yöntem](inceleme/konu_ozeti.md)

**Kapsamlı özet** her alt bölümün ana fikrini, koşullarını ve sonuçlarını kontrol ederek uzar. **Özeti oku** bu görünümle açılır. Kısa ve geniş özetler ayrıca seçilebilir. Kitap kartı girişten sonuca kadar tek bir ses kaydı açar. **Bölüme git** ile başlık seçebilir, **En baştan** ile girişe dönebilirsin. Bölümlerin sonunda otomatik devam etmek için dinleme biçimini **Kesintisiz** olarak bırak. Ek okuma notları ve PDF bağlantıları metinde yer alır. Ekler ayrıca dinlenebilir.

[Kütüphaneyi aç](http://127.0.0.1:8766/reader/player/library.html) · [Derin dinlemeyi dene](http://127.0.0.1:8766/reader/player/listen.html?id=p09_huang2024&edition=deep) · [Araştırma ve deney sonuçları](inceleme/yerel_uretim.md)

Kütüphanede **Yerel üretim açık** yazıyorsa İngilizce, metin katmanı olan PDF’yi proje kökündeki **sources** klasörüne kopyala. Görünmüyorsa **OtomatikUret.cmd** dosyasını çalıştır. Bu komut varsa açık sunucuyu kullanır, yoksa yalnızca bu bilgisayardan erişilen oynatıcıyı başlatır. Kütüphane sayfası açıkken kendini yeniler.

İzleyici dosyanın boyutu ve değiştirilme tarihi iki tarama boyunca sabit kalınca yerel modellerle çalışır. Önce metin ve sayfa konumları, ardından kısa ve geniş özet, çalışma soruları, tam ses, özet sesi, video ve pasajlar hazırlanır. Denetimden geçen dizin yayımlanır. Daha önce işlenmiş bir PDF aynı adla değiştirilirse önceki kayıt başarılı değişim sonrasında `output/.previous` altında kalır. Aynı içeriğe sahip aynı adlı dosya yeniden üretilmez.

Makine açık kalmalı. **UretimiDurdur.cmd** açık işi bitirip izlemeyi kapatır. Windows başlangıcına servis kurulmaz. Yeniden başlatma sonrasında **OtomatikUret.cmd** ile izlemeyi açabilirsin. İzleyici çalışırken aynı klasör için ikinci bir toplu üretim başlatma. Proje OneDrive altında ise eşitleme Windows ve OneDrive ayarlarına bağlıdır.

**Derin dinle** kısa kaydı korur, ana metinden ek pasajları araya yerleştirir. Uygun ek pasaj bulunamazsa yalnızca **Akıcı dinle** bağlantısı görünür. **Kayıt dışındaki alıntılar** içinde sayı veya koşul filtresiyle ara, varsa tam sesten dinle veya PDF’yi aç. **Hatırlama molası** her pasaj bitince bir boşluk doldurma sorusu gösterir. **Ayarlar** içinden uzun duraklamadan sonra cümle başına dönmeyi açabilirsin.

## Tüm kütüphaneyi üret

[Akıcı dinlemeyi dene](http://127.0.0.1:8766/reader/player/listen.html?id=p03_vaswani2017) · [Yeniden doğrulama ve dinleme ölçümleri](inceleme/tamamlama.md)

**Akıcı dinle** artık otomatik kısa özetin tüm cümlelerini kaynak sırasına ve sonuç bölümüne göre düzenler. Ek bağlam cümleleri de seslendirilir. [Q, K ve V matrislerinin anlatıldığı konumu aç](http://127.0.0.1:8766/reader/player/listen.html?id=p03_vaswani2017&t=134.39). Bağlantıda `t` saniye cinsinden başlangıç konumudur.

**Geniş özeti oku** seçildiğinde kısa özetin dışındaki ölçümler, koşullar ve örnekler de görünür. Yerel modeller yeni alıntılardan sonra eşleşmeyi tekrar ölçer. **Kapsam** sekmesi taranan adayların ilk ve son durumunu, varsa incelenmesi gereken alıntıları gösterir. Özetin her önemli bilgiyi taşıdığı garanti edilemez.

**Akıcı dinle** seçilmiş İngilizce pasajları cümle cümle vurgular. Bir cümleye dokunarak oradan başla. Sayfa numarası kaynak paragrafını açar. **PDF’de göster** ilgili satırlara ve varsa tam ses kaydındaki konuma gider. Alttaki menüden cümle tekrarını, cümle veya pasaj sonunda durmayı seçebilirsin. **Ayarlar** altında sonraki kayda otomatik geçiş bulunur. İşaretler ve konumlar bu tarayıcıda saklanır. Boşluk oynatır veya durdurur, yön tuşları cümle değiştirir, B işaretler, R tekrarlar.

Tam metin ve kısa özet oynatıcısında **Ayarlar → Dinleme biçimi** cümle tekrarı ve cümlede durma seçeneklerini açar. **Yeri işaretle** ile cümle başını kaydet. İki sesin işaretleri ayrıdır.

[Kütüphane](http://127.0.0.1:8766/reader/player/library.html) sayfasında başlığa veya yazara göre ara. **Özeti oku** kısa metni, geniş özeti ve kapsamı açar. **Özet** ve **Tam ses** kayıtları sayfadan ayrılmadan dinletir. **MP4** kelime vurgulu videoyu açar. Başlığa tıklayarak PDF ve sesin birlikte ilerlediği oynatıcıya geçebilirsin.

Proje kökündeki **TumunuUret.cmd** yeni PDF’ler dahil tüm kayıtları tarar. Her kayıt için yerel özet, çalışma kartları, kısa özet sesi, ana ses ve 1080p video arar. Hazır dosyaları tekrar üretmeden eksikleri tamamlar. Yerel model, ses ve görüntü araçlarının kurulu olması gerekir. Ollama kapalıysa üretken aşama eksik gösterilir. Başlatıcı, yerel yöntemle üretilmiş bir özet hazır olmadan tam başarı bildirmez.

| Komut | İşlev |
|---|---|
| `.\TumunuUret.cmd` | Akıcı dinleme dahil eksik dosyaları üretir, doğrular ve kütüphaneyi günceller. |
| `.\TumunuUret.cmd --cpu` | Ses, hizalama ve video kodlamasını işlemcide yapar. |
| `.\TumunuUret.cmd --inbox` | İzleyici kapalıyken yeni ve değişen PDF’leri bir kez işler. |
| `.\TumunuUret.cmd --verify --gate` | Dosyaları, kaynakları ve duraklamaları denetler. Her kayıt için checks.json yazar. |
| `.\TumunuUret.cmd --verify` | Ses, MP4, pasaj zamanları ve kaynak bağlantılarını denetler. Kütüphane dizinini ve dinleme listesini yeniler. |
| `.\OzetIzle.cmd` | Yalnızca yeni ve değişen makalelerin özetini hazırlar. |

Sunucu açık değilse proje kökünde çalıştır.

```powershell
& "$env:USERPROFILE\.strudy\main\Scripts\python.exe" reader\serve.py --port 8766
```

Kütüphanesi hazır bir belgenin yalnızca pasajlarını yeniden denetlemek için `reader\listen.py --verify --only p03_vaswani2017` betiğini ana ortamın Python'u ile çalıştır. Aynı komutta `--verify` çıkarılırsa eksik veya eski pasajlar üretilir. Tek başına çalışan betik varsayılan olarak işlemciyi kullanır. `--gpu` yerel GPU kuyruğuna girer. Güncel sesler `output/updated/listening.json` içinde listelenir.

Kütüphane tamamen otomatik özetleri açar. Düzenlenmiş kısa özeti olan belgelerde `summary.local.json` ve `summary.local.m4a` ayrı üretilir. **Düzenlenmiş sürümü aç** düğmesiyle önceki metne dönülebilir. İki sesin dinleme konumu ayrı tutulur.

[Dinleme kontrolünde](http://127.0.0.1:8766/output/updated/quality.html) belge adını açıp süreye basarak işaretlenen parçayı dinle. **Ses tanımanın duyduğu** ile kaynak metni karşılaştırabilirsin. Öncelikle tekrar, metin farkı ve zaman eşleşmesi uyarılarına bak. Özel adlar, teknik terimler ve kısaltmalar ses tanımayı yanıltabilir.

Kapsamlı özette `TumunuUret.cmd` her üretimden sonra son ses dosyalarını denetler. `reader/voice_repair.py` uyarı alan cümleler için farklı okunuş ve hızları yerel Kokoro ile dener. Wav2Vec2 her denemeyi beklenen metni görmeden yazıya döker. Sistem sıkıştırmayı ve kitap birleştirmesini tamamladıktan sonra sesleri tekrar denetler. Birleşik dosya değişirse tüm bölümler yeniden kontrol edilir. En fazla üç turda, yeni uyarı oluşturmadan önceki uyarıları azaltan sürüm kaydedilir. Eksik son veya tekrar kalırsa üretim durur. Çözülemeyen diğer uyarılar raporda kalır.

[Tekrar denetlenen seslerde](http://127.0.0.1:8766/output/updated/quality.html#yeniden-dinle) okunuşu, PDF alıntısını ve tanınan metni karşılaştırabilirsin. Okunuşta sayı ve birimler açılabilir. Ekrandaki alıntılar ve kaynak bağlantıları korunur. `TumunuUret.cmd --verify --gate` sesi değiştirmeden mevcut sürümü kontrol eder. Karşılaştırma için `reader/inceleme/ses_kaniti.py --all` tüm parçaları önbelleksiz dinler ve ayrıca soru kümesini ölçer. Üretim aşaması soru kümesini kullanmaz.

Yeni toplu üretimde Kokoro `af_heart` sesi kullanılır. Daha önce tamamlanmış ana kaydın motoru ve sesi korunur. Wav2Vec2 kelime zamanlarını çıkarır, metni karşılaştırır ve belirgin hata görülen parçalar yeniden denenir. İsimler, formüller ve farklı dillerdeki örnekler kontrol gerektirebilir. MP4, varsayılan oynatıcı gibi kaynakçayı ve metin içi atıfları atlar. Zamanları ana kayda göre daha kısa olabilir. Seslendirme için ayrıştırıcının okuma metni kullanılır. Örneğin tablo hücreleri PDF’de incelenir.

Üretim kesilirse aynı komut yeniden çalıştırılabilir. Model ve ses parçası önbelleği `%USERPROFILE%\.strudy` altındadır. Ağır model işleri için GPU sırası süreç kapandığında serbest kalır. Doğrulama, dosya sürelerini ve video boyutunu kontrol eder. Başlangıçtan, ortadan ve sona yakın konumdan ses ve görüntü örnekleri çözer. Okumanın hatasız olduğunu kanıtlamaz.

## Kurulum (bir kez)
```powershell
powershell -ExecutionPolicy Bypass -File reader\setup.ps1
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
& $py reader\serve.py --open                                     # oynatıcı: http://localhost:8765/reader/player/
```
Bölüm kimlikleri `output\chapters.json` içindedir: `introduction`, `ch01` … `ch38`, `conclusions`,
`appendixa`, `appendixb`.

## Okuma ve çalışma

[Oynatıcıyı aç](http://127.0.0.1:8765/reader/player/?id=p03_vaswani2017) · [Önceki kayıtları aç](http://127.0.0.1:8765/reader/player/?original=1&id=p03_vaswani2017) · [İlk inceleme ve dinleme deneyi](inceleme/README.md)

- **PDF sayfası** özgün düzeni gösterir. **Akıcı metin** seçilebilir, yazı boyutu ayarlanabilir. Ses zamanına bağlı bir kelimeye tıklamak o noktadan dinlemeyi başlatır. Tabloların yerleşimi ve karmaşık formüller için PDF görünümünü kullan.
- **Takip et** kapalıysa sayfalar ses konumunu değiştirmeden gezilir. **Okunan yere dön** takibi yeniden açar. **Yalnız ses** sayfayı gizler. Hız ve dinleme konumu her kitap ve makale için bu tarayıcıda saklanır.
- **Özeti oku** her cümlenin altında kaynak paragraflarını açar. Sayfa düğmeleri ilgili yeri vurgular. Ses zamanı bulunan yerlerde **Metinde dinle** görünür. **Özeti dinle** yalnızca seslendirilmiş özetlerde çıkar. `O` ile geçiş yapabilir, `Enter` ile seçilen kaynağa dönebilirsin.
- **Çalış** sesi durdurur ve yerel modelin sorusunu ya da boşluk doldurma kartını gösterir. Yanıtı açınca özgün cümleyi ve sayfayı kontrol et. Tekrar işaretlediklerin sonraki turda öne alınır. Ayarlardan bölüm sonunda bir soru sorulmasını açabilirsin. Yanıtlar kişisel değerlendirmedir.
- **Ses düzeyini dengele** ölçülen parçaları oynatma sırasında en fazla −24 LUFS düzeyine kısar. Dosyayı değiştirmez. Yeni kayıtlar kodlama sırasında −20 LUFS hedefine ve en çok −1 dBTP tepe değerine göre hazırlanır. Tepe sınırı önceliklidir.

## PDF’den otomatik özet

**OzetIzle.cmd** dosyasına çift tıkla ve pencereyi açık tut. Metin katmanı olan İngilizce makaleleri `sources` klasörüne koy. Hazır mesajı gelince açık oynatıcıyı yenile. Özet yazmana, dosyayı belirli bir kalıba göre adlandırmana veya kaynak paragrafı seçmene gerek yok.

Bir defada bütün kütüphaneyi işlemek için **Ozetle.cmd** dosyasına çift tıkla. Yeni makaleler önce işlenir. Kalan kitap bölümleri ve makaleler için güncel sonuçlar atlanır. Biten yeni dosyalar kütüphaneye eklenir.

**Özeti oku → Kısa özet** ana fikirleri gösterir. **Geniş özet** bölüm sırasıyla ek ayrıntıları, soruları ve kontrolü geçen kısaltmaları ekler. Her kısaltmanın altından özgün alıntıyı açabilirsin. **Kapsam** hangi bölümlerin bağlantılı olduğunu, hangi ifadelerin yalnızca benzediğini ve nerede PDF’ye bakmak gerektiğini gösterir. **Çalış** açık uçlu soruları ve boşluk doldurma kartlarını kaynaklarıyla sunar. [Araştırma, deney ve sınırlamalar](inceleme/kapsam.md)

```powershell
.\Ozetle.cmd --watch                            # yeni ve değişen makaleleri izle
.\Ozetle.cmd --chapter p04_bayram2025           # tek makale
.\Ozetle.cmd --library --encoders-only          # yalnızca yerel cümle seçimi ve kapsam
.\Ozetle.cmd --papers --local                   # makalelere soru ve kısaltma da ekle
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

`Ozetle.cmd` işlemcide çalışır ve sonuçları `output/updated` altına yazar. Oynatıcı bu klasörün `library.json` dizinini öncelikli kullanır. `?original=1` eski sürümü açar. Önceden düzenlenmiş veya ses zamanları eklenmiş kısa özetler korunur. Üretilmiş eski alıntı özetleri ilk değişiklikte `summary.baseline.json` olarak saklanır. `--force` kapsamı yeniden hesaplar, düzenlenmiş kısa özeti korur.

Ana kayıtla birlikte kaynaklı özeti oluşturmak ve ayrıca kısa özeti seslendirmek için aşağıdaki komutlar kullanılabilir. Ses üretimi mevcut TTS ve hizalama ortamlarını gerektirir. Aynı çıktı dizininde ana kayıt varsa özet onun sesini kullanır. Geniş özet okuma içindir.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
$env:STRUDY_OUTPUT = Join-Path (Get-Location) 'output\updated'
& $py reader\build.py --chapter p03_vaswani2017 --engine voxcpm --voice mix01_desc --summary
& $py reader\summarize.py --chapter p03_vaswani2017 --local --audio --engine kokoro --voice af_heart
& $py reader\library.py --levels
& $py -m unittest discover -s reader/tests -v
& $py reader\inceleme\kapsam_deneyi.py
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
