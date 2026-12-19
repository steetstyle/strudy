# Strudy | Ses, okuma ve özet kalitesi

> Bu rapor ilk ölçümlere aittir. Uygulanan değişiklikler ve yeniden çalıştırma adımları [okuyucu kılavuzunda](../README.md) yer alıyor. [Güncel oynatıcıyı aç](http://127.0.0.1:8765/reader/player/?id=p03_vaswani2017).

13 Aralık 2026 · Yerel inceleme ve deney sonuçları

**İlk iş, PDF’deki anlamı seslendirmeye ve özete kadar korumak.** Mevcut oynatıcı kelimeleri PDF üzerinde takip ediyor, cümleye geri dönebiliyor ve özetten tam metne geçebiliyor. Bunlar iyi bir temel. En ciddi hata daha erken oluşuyor. Bir üs çıkarma işlemine dönüştüğünde, ses motoru hatalı metni kusursuz okuyabilir ve kalite kontrolü bunu başarılı sayabilir.

[Sesleri kör karşılaştır ve üç örneği dinle](http://127.0.0.1:8765/reader/research/listen.html) · [Yerel HTML](listen.html) · [Ölçüm betiği](measure.py) · [Kaynak bulma deneyi](evidence_experiment.py)

| Öncelik | Değişiklik | Denemede başarı nasıl anlaşılır? |
|---|---|---|
| 1 | Ham PDF bilgisini, dinlenecek metni ve özet kanıtını ayır | Üs, eksi ve kesir anlamı korunur. Atlanan tablo hücresi ve açıklayıcı parantez özete kaynak olabilir. |
| 2 | Özeti iddia bazında doğrula ve kaynak içi çelişkiyi göster | Dinleyici her sayının hangi deneyden geldiğini açabilir. Uyuşmayan iki değer sessizce tek değere inmez. |
| 3 | Ses tanıma puanını, ses düzeyini ve insan tercihlerini ayrı izle | Yeniden üretim kararları gerçek dinleme hatalarıyla karşılaştırılır. Sesler aynı düzeyde dinlenir. |
| 4 | Okuma biçimini ve hızı kişiselleştir | Kullanıcı kaynakta serbestçe gezebilir. Hangi ayarın işe yaradığı ertesi gün hatırlama ve geri sarma ile ölçülür. |

## Neyi inceledim?

- Kitabın giriş, 38 bölüm, sonuç ve iki ekinden oluşan 42 kaydında 438 sayfa çıktısı, yaklaşık 17 saat 52 dakika ses ve 3.939 kalite kaydı var. Makalelerde 11 PDF’nin 245 sayfalık çıkarımını taradım. Tüm sayfaları elle karşılaştırmadım. Görsel kontrolü kitap s. 21, p03 s. 1–10 ve p04 s. 7 üzerinde yaptım.
- Ölçüm sırasında tam ses ve kalite kaydı bulunan makaleler p03 ve p04’tü. Yalnızca p03 için üretilmiş, sesli bir özet vardı. Makale üretimi sürüyordu. p03’ün 141 parçası güncel kodla eşleşti. p04’ün eski 189 parçası ile yeni hazırlığın 199 parçası farklıydı. Kitaba ait 42 eski kayıtta sürüm parmak izi yok. Bu yüzden sonuçlar **diskteki sürümlere** aittir.
- Beş yerel ses denemesi sayfasının açıklama ve ölçümlerini, çıktı kayıtlarını ve kaynak kodu inceledim. Mevcut sesleri FFmpeg ile ölçtüm. Dinleyici anketi yapmadım, yeni TTS veya özet modeli çalıştırmadım. Üretim kodu, PDF’ler ve mevcut kayıtlar değişmedi.

## 1. PDF okuma ve bilimsel ifadeler

### Bir işlem işareti bütün sonucu değiştirebiliyor

[Transformer, s. 7](../../output/p03_vaswani2017/pages/p007.png) üzerindeki Adam parametresi **ε = 10⁻⁹**. Tam seste yaklaşık **23:18** konumunda, `p03_vaswani2017_0077` parçasının girdisinde ve otomatik geri yazımında *ten minus nine* geçiyor. Kayıtlı hata puanı yalnızca %0,62. Doğru okuma *ten to the power minus nine*.

[PDF çıkarıcı](../extract.py#L24) karakterlerin taban çizgilerini görüyor. Bu örnekte taban rakamları 206,27, üstteki eksi ve 9 ise 209,88 PDF biriminde. Aradaki 3,61 birim [birleştirme eşiğinin](../extract.py#L69) altında. Düzleşen metinde üs bilgisi kalmıyor. Ayrıca [NFKC normalleştirmesi](../textprep.py#L58) doğrudan gelen Unicode üst simgeleri de düzleştiriyor.

**Yerel deneme.** [Ölçüm betiği](measure.py) iki sayfada 10 ile başlayan sayısal dizileri inceliyor. Sonraki işaretin taban çizgisi ilk rakam yüksekliğinin dörtte birinden fazla yükselmiş ve karakter yüksekliği %90’ın altına inmişse üs adayı saydım. 7. sayfadaki 10⁻⁹ ve 8. sayfadaki 14 pozitif üs yakalandı. P100 ve 100.000 içindeki dört düz rakam dizisi değişmedi. Bu iki sayfa için işe yarayan bir işaret. Başka yazı tiplerinde, dipnotlarda ve farklı tabanlarda doğrulanmalı.

| Girdi | Yerel deneme sonucu | Beklenen davranış |
|---|---|---|
| `17×24`, `28.4` | Çarpma ve ondalık doğru açılıyor | Bunları koruyan test ekle |
| `10⁻⁹` ve `10−9` | İkisi de *ten minus nine* | İlki üs, ikincisi çıkarma olarak kalsın |
| `512²` | 5122 gibi okunacak metin oluşuyor | *five hundred twelve squared* |
| `-3.5%` ve `−3.5%` | ASCII eksi, hizalama metninde kayboluyor | İki biçimde de *minus* bulunsun |
| `1e-4`, `p<0.05`, `¼` | Sırasıyla üs, karşılaştırma ve kesir anlamı eksik | Bilimsel gösterim, *less than* ve *one quarter* için kural ekle |

İlk örneğin dışındaki ek test girdileri, kodun davranışını sınayan yapay örnekleri de içeriyor. Hepsinin mevcut seslerde duyulduğu anlamına gelmiyor.

**Uygulama.** Karakter konumu kaybolmadan `raw_text`, `math_text`, `spoken_text` ve kutu kimliklerini üret. Önce açık üst simgeleri, kesirleri ve bilimsel gösterimi işle. Düz `10−9` için bağlamsız üs tahmini yapma. Karmaşık kesirlerde varsa aynı sürümün MathML/LaTeX kaynağını kullan. Yapı çözülemiyorsa ekranda aslı kalsın, dinleyiciye denklem numarası ve yakınındaki açıklama sunulsun. [Sproat ve Jaitly](https://arxiv.org/abs/1611.00068) yüksek toplam doğrulukla birlikte anlam değiştiren seyrek hataların görülebildiğini gösteriyor. [Frankel ve Brownstein](https://files.eric.ed.gov/fulltext/ED570858.pdf) matematiksel yapıların sınırlarını belirtmede sözcük ve durak ipuçlarını inceliyor.

### Tablolar ve parantezler için iki ayrı seçim gerekiyor

- **p03, 23:52–24:07.** Düzenlileştirme cümlesiyle açıklaması arasına [Tablo 2’nin](../../output/p03_vaswani2017/pages/p008.png) birkaç etiketi ve ByteNet satırı giriyor. Transformer’ın 41,8 hücresi ise `speak=false`. 7. sayfadaki parantezli 3,5 gün bilgisi de o paragraftan düşmüş. Aynı süre başka yerlerde korunuyor.
- **p04, [s. 7](../../output/p04_bayram2025/pages/p007.png).** İlk tablodaki 2,91 ve 1,99 değerleri elenirken ikinci tablo %90,29 ve %85,80 dahil düz metne ekleniyor. Türkçe kök ve ek ayrımını gösteren “kitaplarımızdan” örneği parantez içinde olduğu için çıkarılıyor. Bu makale açısından örnek özellikle değerli.
- 11 makalenin [özet girdisindeki](../summarize.py#L42) 1.195 paragrafın 196’sı dört sözcükten kısa. Aralarında meşru kısa ifadeler, şekil etiketleri ve parçalanmış formüller var. Bu sayı bir hata oranı değildir.

[Tablo tespiti](../extract_paper.py#L73) ve [parantez kuralı](../extract_paper.py#L771) dinleme tercihlerini etkilesin. Özetleyiciye ayrıca özgün blok, tür, sayfa, hücre başlıkları, birim ve kaynak kutuları verilsin. Tabloyu dinlemek istemeyen kişi de sonuç değerini özetten açabilsin. Önce Türkçe örnek, tablo, çift sütun ve sayfa sonları içeren elle etiketlenmiş 20 sayfada metin, formül, tablo ve okuma sırasını ayrı ölç. [OmniDocBench](https://openaccess.thecvf.com/content/CVPR2025/papers/Ouyang_OmniDocBench_Benchmarking_Diverse_PDF_Document_Parsing_with_Comprehensive_Annotations_CVPR_2025_paper.pdf) bu ayrım için iyi bir örnek.

## 2. Ses kalitesi

### Kayıtlı hata puanı neyi gösteriyor?

[align.py](../align.py#L79) içindeki `cer`, 1 eksi `SequenceMatcher.ratio()`. [Standart karakter hata oranı](https://github.com/huggingface/evaluate/blob/main/metrics/cer/cer.py) ise en az ekleme, silme ve değiştirme sayısının referans karakter sayısına oranı. [Üretim](../build.py#L35) %12’yi geçince üç kez daha deniyor, ardından en iyi parçayı saklıyor.

Mevcut `qc` kayıtlarında saklanan seslendirme metninden büyük harfli hizalama hedefini yeniden oluşturdum. Boşlukları saydım. Tüm 4.288 kayıtta eski puanı dört basamakta yeniden ürettim. Aşağıdaki standart CER, toplam düzenleme sayısının toplam referans uzunluğuna bölümüdür.

| Kayıt | Parça | Mevcut puan > %12 | Standart CER > %12 | Toplam CER |
|---|---:|---:|---:|---:|
| Kitap · Ming / Charlotte | 3.939 | 1 | 4 | %0,83 |
| p03 · VoxCPM2 / mix01_desc | 141 | 0 | 7 | %3,35 |
| p04 · VoxCPM2 / mix_c_p, eski sürüm | 189 | 34 | 53 | %8,73 |
| p03 özeti · VoxCPM2 / mix01_desc | 19 | 0 | 0 | %1,46 |

**Nasıl yorumlanmalı?** Aynı eşik yalnızca farkı görünür kılmak için kullanıldı. p03’te yeni işaretlenen yedi parçanın altısı kaynakça, biri çok başlı dikkat formülü. p04’te Türkçeye özgü harfler içeren 32 parçanın 18’i eski eşikten geçtiği için inceleme gerektiriyor. Kullanılan [wav2vec2 modeli İngilizce](https://huggingface.co/facebook/wav2vec2-large-960h-lv60-self). Tanıyıcının adı yanlış yazması, anlatıcının yanlış söylediğini kanıtlamaz. Farklı metinleri ve farklı üretim sürümlerini karşılaştırarak motor sıralaması yapılamaz.

Önerim eski puanı `sequence_error` adıyla saklayıp standart CER, sayı/birim uyuşmazlığı, tekrarlanan ifade ve kayıp son cümle için ayrı işaretler eklemek. İngilizce anlatı, Türkçe örnek, denklem ve kaynakçayı ayrı örnekle. İnsan dinlemesiyle etiketlenmiş gerçek hatalarda yanlış alarm ve kaçırma oranını görmeden %12 eşiğini yeni metriğe taşıma. [Taylor ve Richmond](https://www.isca-archive.org/interspeech_2021/taylor21_interspeech.pdf) otomatik konuşma tanımayla anlaşılırlık ölçümünde örnek sayısının önemini gösteriyor.

### Hangi ses daha iyi?

Mevcut [35 seslik galeride](../../output/samples/voices/index.html) tüm kısa örneklerin kayıtlı hata puanı sıfır, hızları 120–234 kelime/dk. [Karışım denemesinde](../../output/samples/mix/index.html) iki makale sesi de 201 kelime/dk olarak raporlanmış. Bu verilerden tek bir ses seçilemez. [Clark ve arkadaşları](https://www.isca-archive.org/ssw_2019/clark19_ssw.pdf) aynı malzemenin tek cümle ve paragraf değerlendirmelerinde farklı sonuçlar verebildiğini buldu.

- [Altı uzun örneğin](../../output/samples/ab/index.html) bütünleşik ses düzeyini FFmpeg ile ölçtüm. Aralık −28,3 ile −23,6 LUFS. 4,7 LU fark var. Kısa iki makale sesi örneği −16,4 ve −17,8 LUFS. Kitabın 42 dosyası −23,2 ile −20,5 LUFS arasında. p03 ana kayıt ve özetin ikisi de −18,5 LUFS.
- [Kör dinleme sayfası](listen.html) sekiz kaydı dört çiftte sunuyor. İsimler seçimden sonra açılıyor. Kazançlar en sessiz örneğe göre yalnızca aşağı ayarlandı. Aynı katsayılarla FFmpeg’de tekrar ölçtüğümde sekiz dosya da −28,3 LUFS çıktı. Bu değer deney içindir. Kayıtlar değişmedi. Ses düzeyi ayarına izin vermeyen tarayıcılar sonucu etkileyebilir.
- Üretimde [bölüm](../build.py) ve [özet](../summarize.py#L361) için ortak bir son işlem kullan. AAC’ye dönüştürdükten sonra bütünleşik ses düzeyini ve gerçek tepeyi ölç. [EBU R 128](https://tech.ebu.ch/publications/r128/) ve [ITU-R BS.1770-5](https://www.itu.int/dms_pubrec/itu-r/rec/bs/R-REC-BS.1770-5-202311-I%21%21PDF-E.pdf) ölçüm referanslarıdır. Yerel dinleme hedefini kullanıcı ortamında seç.

**Sonraki ses deneyi.** Aynı sesle cümle cümle ve paragraf halinde üretilmiş ikinci çiftten başla. Ardından aynı anlatıcıyla teknik bir pasaj, diyalog ve 5–10 dakikalık bir bölüm karşılaştır. Hız ve ses düzeyini sabit tut. Kelime atlama, sayıyı doğru duyma, doğal durak ve dinleme yorgunluğunu ayrı kaydet. Mevcut [durak kodu](../build.py#L176) sessizlik bulamadığında iki zamanın ortasına da sessizlik koyabiliyor. Bu sınırları özellikle dinle. Sayfa yalnızca kişisel karşılaştırma sağlar, toplu tercih sonucu üretmez.

## 3. Özet ve kaynağa dönüş

### Tek bir çeviri puanı neden kesin verilemez?

Yerel [Transformer PDF’sinde](../../sources/p03_vaswani2017.pdf) İngilizce–Fransızca çeviri için s. 1’deki özet ve s. 8’deki Tablo 2 **41,8 BLEU**, s. 8 bölüm 6.1 **41,0 BLEU** bildiriyor. Üretilmiş özette 03:56 civarı 41,0 seçilmiş. Kaynağın kendi içinde uyuşmazlık var. Bu sayıyı modelin uydurduğunu söylemek de hatalı olur.

**Önerilen sesli ifade** — “Yazarlar İngilizceden Fransızcaya çeviri sonucunu tabloda 41,8, sonuç paragrafında ise 41,0 BLEU olarak bildiriyor.” Ekranda iki ayrı konuma geçiş verilmeli. Yalnızca aynı deney, dil yönü, model boyutu, veri kümesi ve birime ait sayılar karşılaştırılmalı. Örneğin 28,4 İngilizce–Almanca sonucudur.

### Paragraf bulma deneyi

Mevcut [özet](../../output/p03_vaswani2017/summary.json) 596 kelime, 27 cümle, 4 dakika 44 saniye. [İstem](../summarize.py#L223) 500 kelime hedef ve 575 kelime üst sınır veriyor. Üst sınır 21 kelime aşılmış. Ses süresi önemliyse başlıklar ve duraklarla birlikte gerçek süreyi ölçmek daha kullanışlı.

Her cümle için kaynakta bulmak istediğim bir veya daha fazla paragrafı elle işaretledim. Toplam 38 hedef eşleşme var. Aşağıdaki ölçüm, cümle için seçilen paragraflar arasında hedeflerin hepsinin bulunup bulunmadığına bakıyor. Bir cümleyi destekleyebilecek alternatif pasajlar olabilir. Hedeflerin bulunması iddianın doğruluğunu tek başına ölçmez.

| Yöntem | Tüm hedefleri bulunan cümle | Bulunan hedef | Toplam öneri |
|---|---:|---:|---:|
| Kayıtlı kaynaklar | 20/27 | 28/38 | 33 |
| MiniLM benzerliğinde ilk üç | 23/27 | 33/38 | 81 |
| En yakın paragraf + eksik terimleri kapsayan en fazla iki ek aday | 25/27 | 36/38 | 64 |
| Aynı yöntem, her cümlede mevcut bağlantı sayısıyla sınırlı | 20/27 | 29/38 | 33 |

**Karar.** Ek paragraflar doğrulayıcının aday havuzuna girsin. Ekranda otomatik olarak hepsini boyama. 64 adayın 28’i tanımlı hedeflerin dışında kalıyor. Aynı bağlantı sayısında eksiksiz kapsama artmadı. Etiketleri ve yöntemi bu makaleyi görerek hazırladım. Bu küçük denemenin bağımsız testi diğer makaleler ve kitap bölümleri olmalı.

| Özet zamanı | Mevcut bağlantının sınırı | Kontrol edilecek yer |
|---|---|---|
| 02:01 | Paragraf 15, dikkat hesabının nasıl ölçeklendiğini açıklamıyor | 16 ve 18, s. 4 |
| 02:26 | 44 konum bilgisini açıklıyor. Sinüs ve kosinüs 45’te | 44 ve 45, s. 6 |
| 03:32 | 65 üç yöntem olduğunu söylüyor. İki adet 0,1 değeri görünmüyor | 65, 69 ve 70, s. 7–8 |
| 03:56 | 74’te 41,0 var. Aynı ölçüm için başka değer de var | Paragraf 0, Tablo 2 ve 74 |
| 04:08 | 81 ve 86 görev ile genel sonucu veriyor. Ayarlamanın sınırlı olduğu ifade 85’te | 85 ve 86, s. 10 |

Paragraf numaraları `summary.json` içindeki sıfır tabanlı dizinlerdir. Model istemindeki P1, dizin 0’a karşılık gelir. [Deney betiğinde](evidence_experiment.py) metin değişirse eski etiketlerle sonuç üretilmez.

### Özetleme akışında önerilen değişiklikler

1. **Kanıtı yazarken taşı.** [Bugünkü eşleştirme](../summarize.py#L187) özeti yazdıktan sonra benzer paragraflar arıyor. Önce bölüm bazında iddia, paragraf kimliği, kısa destekleyici ifade, sayfa ve varsa sayı/birim alanlarını çıkar. Okunacak cümleyi bundan üret. Destekleyici ifadenin ilgili kaynakta gerçekten yer aldığını kontrol et. [FActScore](https://aclanthology.org/2023.emnlp-main.741/) iddiaları küçük parçalara ayırmayı, [ALCE](https://aclanthology.org/2023.emnlp-main.398/) kaynak kalitesini ayrıca değerlendirmeyi destekliyor.
2. **Sayının bağlamını denetle.** [Zhao ve arkadaşları](https://aclanthology.org/2020.findings-emnlp.203/) nicelikleri bağlamında doğrulamayı araştırıyor. Sayıyı kaynakta bulsan bile tablo, ana metin ve makale özetindeki karşılıklarını tara. Uyuşmazlığı ayrı kaydet. Doğrulanamayan sayıyı kesin dille okutma.
3. **Kapsamı ve belirsizliği koru.** Amaç, yöntem, karşılaştırma, sonuç ve sınırlılıklar için ayrı kontrol yap. Kitapta ana fikir, örnek ve yazarın yorumu sırasını kullan. [Isch ve Jennings](https://aclanthology.org/2026.acl-long.746/) 100 makale ve altı modelde nedensellik ve kesinlik gibi anlatım kaymalarını inceledi. [LongSciVerify](https://aclanthology.org/2024.lrec-main.941/) ve [uzun belge metrikleri çalışması](https://aclanthology.org/2026.acl-long.1472/) uzun özetlerin insan etiketleriyle ayrıca sınanması için yol gösteriyor.
4. **Kanıta geçişi netleştir.** Kod benzerlik eşiğini geçenleri paragraf numarasına göre sıralıyor. [Metinde dinle](../player/summary.js#L126) ilkini açıyor. [Vurgulama](../player/summary.js#L190) ilk sayfaya odaklanıyor. En güçlü başlangıç konumunu ayrı tut, diğer sayfalar için “Kaynak 1/3” geçişi ekle. Bağlantı belirsizse pasif veya uyarılı göster.
5. **Eski zamanı ayıkla.** 93 paragrafın 91’inde saklanan yedek zaman ile güncel kutudan hesaplanan zaman arasında bir saniyeden fazla fark var. Ortanca 28,75 sn, en büyük 61,77 sn. Oynatıcı [önce güncel kelime kutularını arıyor](../player/summary.js#L134) ve 93’ünde de hesaplanabilir bir zaman buldum. Bu, 91 yanlış atlama gözlendiği anlamına gelmiyor. Yedek zamanın yanına `book.fp` koy ve eşleşmiyorsa yedeği kullanma. Metin özeti hazırken ses bekleniyorsa [mevcut ses koşulunu](../player/summary.js#L53) kaldırıp yazılı özeti erişilebilir yap.

## 4. Okuyarak ve dinleyerek öğrenme

[Oynatıcı](../player/index.html#L303) kelime ve satır vurgusu, hız ayarı, cümle atlama, dipnot ve atıf seçimleri sunuyor. “Takip et” kapalıyken otomatik kaydırma duruyor, ancak okunan kelime sayfayı değiştirmeye devam ediyor. Görüntü tabanlı sayfanın yanında seçilebilir, yeniden satırlanabilir metin görünümü de yararlı olur.

| Araştırmadan çıkan sonuç | Strudy’de sınanacak özellik |
|---|---|
| [Clinton-Lisell, 2023](https://commons.und.edu/ehb-fac/75/) 30 çalışmada 1.945 katılımcıyı değerlendirdi. Ses eşliğinde okumanın genel avantajı küçük. Kişi hızını kendi belirlediğinde güvenilir fark görülmedi. | “Takip et” kapalıyken sayfayı da serbest bırak. “Okunan yere dön” düğmesi ekle. Sessiz okuma, yalnız dinleme ve eşlikli okuma arasında konumu koru. |
| [Tharumalingam ve arkadaşları, 2025](https://doi.org/10.1007/s10648-025-10003-9) 24 video dersi çalışmasında hız arttıkça test başarısında kayıp buldu. 1,5× ve altında kayıp küçük ve çoğu kez istatistiksel olarak belirsiz. | Hızı kaynak bazında hatırla. İlk denemede 1× ve 1,25× karşılaştır. Tüm kullanıcılara tek bir ideal hız dayatma. |
| [Szpunar, Khan ve Schacter, 2013](https://scholar.harvard.edu/files/novallkhan/files/pnas_szpunar_khan_schacter.pdf) iki deneyde 80 öğrenciyle 21 dakikalık bir video derste aralıklı soruların dikkat ve öğrenmeye katkısını gösterdi. | İsteğe bağlı çalışma modunda bölüm sonunda bir hatırlama sorusu sun. Cevaptan önce özeti gizle, sonrasında destekleyici paragrafı aç. |

Video derslerinin sonuçlarını kitap ve TTS için doğrudan varsaymamak gerekir. Küçük bir kişisel denemede benzer zorlukta farklı pasajları sırayla koşullara dağıt. Aynı pasajı iki kez görmenin etkisini önle. Önce yalnız okuma ile ses eşliğinde okumayı karşılaştır. İkinci turda yalnız hızı değiştir. Hemen ve ertesi gün ana fikir, sayı ve çıkarım soruları sor. Doğru yanıt, toplam süre, geri sarma ve 1–5 yorgunluk puanını kaydet.

**Zamanlama kontrolü.** Kitapta 170.380 kelime kutusunda tek sıfır süreli kayıt yıldız işaretiydi. p03’te 5.283 kutunun tamamı pozitif süreli. Eski p04’te 104 sıfır süreli kayıt da noktalama. Bu kontroller biçimsel tutarlılık gösteriyor. Senkron doğruluğu için en azından kitap, sayı, özel ad ve formül gruplarından elle işaretlenmiş kelime başlangıçlarında ortanca ve 95. yüzdelik mutlak zaman farkını ölç.

## 5. Mevcut makaleleri test malzemesine dönüştürme

Bu makalelerin çoğu dil modelleri üzerine. Özet ve sonuç bölümlerini, özellikle p08 ve p09’un sınırlılıklarını, yerel okuyucuda sınanabilecek özellikler açısından değerlendirdim. Aşağıdaki kontroller öneridir. On birinin tümü için ses veya üretilmiş özet mevcut değildi.

| Yerel kaynak | Okuyucuda kontrol edilecek ayrım |
|---|---|
| [p03 · Transformer](../../sources/p03_vaswani2017.pdf) | Üs ve çıkarma, açıklama ile tablo, aynı deneyde uyuşmayan iki BLEU değeri |
| [p04 · Türkçe tokenizasyon](../../sources/p04_bayram2025.pdf) | Türkçe örnek ve ekler, yüzde ile yüzde puan, farklı metrikler ve başlangıç koşulları |
| [p05 · MGSM](../../sources/p05_shi2022.pdf) | 250 sorunun 10 dile çevrildiğini ve farklı dil koşullarında sınandığını korumak |
| [p07 · Akıl yürütme örnekleri](../../sources/p07_wei2022.pdf) | Örnek sayısı, model ölçeği ve görev türünü sonuçla birlikte korumak |
| [p08 · Bir hatanın devamındaki yanlışlar](../../sources/p08_zhang2024.pdf) | Çalışma İngilizce soru-cevap üzerine. Özetleme için kanıtlanmış bir hata oranı gibi aktarmamak |
| [p09 · Öz düzeltme](../../sources/p09_huang2024.pdf) | Dış geri bildirim olmayan akıl yürütme ile PDF kanıtı verilen doğrulamayı ayırmak. Aynı modele ikinci kez sormanın başarısını ayrıca ölçmek |
| [p10 · Transformer çıkarımı](../../sources/p10_pope2023.pdf) | Token başına 29 ms gecikme ile %76 işlem verimliliğinin farklı toplu işlem boyutlarında ölçüldüğünü korumak |
| [p11 · MMLU](../../sources/p11_hendrycks2021.pdf) | 57 görevdeki ortalamayı tek bir alanın başarısı gibi sunmamak |
| [p12 · GPQA](../../sources/p12_rein2024.pdf) | 448 sorudaki uzman doğruluğunu (%65), uzman olmayanların doğruluğunu (%34), model sonucunu (%39) ve tahmini nesnelliği (%74) ayrı tutmak |
| [p13 · SciBench](../../sources/p13_wang2024.pdf) | En iyi toplam sonuçla tek bir yöntemin her beceride üstün olduğu iddiasını ayırmak |
| [p14 · RAG](../../sources/p14_lewis2020.pdf) | Erişilen pasajın bulunmasıyla, ileri sürülen sonucu gerçekten desteklemesi arasındaki farkı ölçmek |

## Uygulama ve tekrar

İlk sürümde p03’ün 7–8. sayfalarını ve p04’ün 7. sayfasını koruma testlerine al. İkinci adımda aynı koşullarda p04, p08, p09 ve bir kitap bölümü için kaynaklı taslaklar karşılaştır. Önce birincil bağlantı isabetini, sonra tüm iddiaların desteklenmesini ve çelişkilerin yakalanmasını say. İnsan incelemesi öncesinde ses ve video üretmek gereksiz maliyet yaratabilir.

Kitaba sesli özet üretmeden önce motor ile ses eşleşmesini de kontrol et. [Özet sesinde](../summarize.py#L361) varsayılan motor VoxCPM2, ses adı ise varsa kitap kaydından geliyor. Kitap Ming / UK_Charlotte kullanıyor. [VoxCPM2 çalışanı](../engines/worker.py) tanımadığı adı açıklama metni olarak işleyebiliyor. Ana kaydın motorunu ve sesini birlikte devralmak ya da uyumlu bir eşleşme seçmek gerekir.

Proje kökünde PowerShell ile çalıştırılabilir.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
& $py -X utf8 reader\research\measure.py
& $py -X utf8 reader\research\measure.py --seviye
& $py -X utf8 reader\research\evidence_experiment.py
```

İlk komut kayıtlı JSON verilerini ve iki PDF sayfasının karakter konumlarını denetler. İkinci komut ek olarak tüm seslerin düzeyini FFmpeg ile ölçer. Üçüncü komut mevcut MiniLM önbelleğini çevrimdışı ve CPU üzerinde kullanır. Kaynak bulma testinde sayılar sırasıyla cümle, hedefler, kayıtlı bağlar, benzerlikte ilk üç, terim kapsamı ve eşit bağlantı sayılı sonuçtur.

Dinleme sayfası mevcut yerel sunucuda açılır. Sunucu kapalıysa `& $py reader\serve.py` ile başlatılabilir. [HTML dosyası](listen.html) aynı proje dizin yapısıyla doğrudan da açılabilir. Sayfadaki düzeyler ve kesit zamanları ölçülen sürüme bağlıdır. Sesler yeniden üretilirse bunları yeniden ölçmek gerekir.
