# Derin dinleme ve yerel üretim deneyi

[15 Aralık güncellemesi · Geniş özeti tekrar denetleme, Akıcı dinle ve güncel ölçümler](completion.md). Aşağıdaki sayılar önceki sürüme aittir.

14 Aralık 2026 · [Kütüphane](http://127.0.0.1:8766/reader/player/library.html) · [Huang örneği](http://127.0.0.1:8766/reader/player/listen.html?id=p09_huang2024&edition=deep) · [Ses uyarıları](http://127.0.0.1:8766/output/updated/quality.html)

## Bir PDF için sistemin yaptığı işler

1. **Girdiyi tanıma.** İzleyici `sources` klasörünü beş saniye arayla tarar. Boyutu ve değiştirilme zamanı sabit kalan PDF’nin SHA-256 özetini alır. Daha önce üretilmiş dosyalar ilk taramada tarih, dizin ve oynatılabilirlik kontrolleriyle tanınır. Aynı adla gelen yeni bir sürüm için geçici bir çalışma dizini açılır.
2. **Metin ve sorular.** PDFium sayfaları ve satır konumlarını çıkarır. MiniLM ve MS MARCO metnin bölümlerine uygun cümleleri sıralar. Yerel Qwen3 1.7B soru ve kısaltma önerir. Sayı, koşul, benzerlik ve DeBERTa destek denetimlerinden geçmeyen kısaltmanın yerine özgün alıntı kalır. Öncesine gönderme yapan veya hemen ardından bir istisna gelen cümleye, uygunsa aynı paragraftan bağlam eklenir.
3. **Dinleme.** Kısa kayda, makalelerde yöntem, karşılaştırma, bulgu ve sınırları açıklayan en çok dört pasaj eklenir. Kitap bölümlerinde en çok iki örnek veya karşıtlık eklenir. Her ek pasaj aynı paragrafta yan yana bulunan iki ile dört cümleden oluşur. Model sıralamasının yanında okunabilirlik, açık atıf, sözcük sayısı ve tekrar filtreleri kullanılır. Kısa sürümün tüm cümleleri korunur. Ek pasaj bulunmadığında aynı içeriğe ikinci bağlantı gösterilmez.
4. **Ses ve görüntü.** Kokoro İngilizce konuşmayı sentezler. Wav2Vec2 kaydı metinle hizalar ve tanıdığı kelimeleri döndürür. Şüpheli pasaj cümlelerinde 1,00×, 0,94× ve 1,04× hızları denenir. Sırasıyla eksik hizalama, kesilme ve tekrar, sayılar, yüksek metin farkı, birimler ve karakter hata oranı karşılaştırılır. FFmpeg ve PyAV ses kodlama ve 1080p video işlerini yapar. Başarıyla üretilmiş eski ana kayıtlar korunur.
5. **Yayın kararı.** Yerel denetleyici ses ve videoyu açar, cümlelerin kaynak konumunu ve sürelerini, kısa ve derin sürüm arasındaki ilişkiyi ve sessiz aralıkları sınar. Kaynak uyuşmazlığı, bitmemiş zorunlu aşama, tekrarlayan veya kesilen pasaj, geçersiz zaman ya da 300 ms altı geçiş yeni sürümün yayımlanmasını engeller. Belirsiz sayı ve birimler kontrol listesinde kalır. Başarılı denetim `output/updated/<belge>/checks.json` dosyasına kaydedilir.
6. **Hata kurtarma.** İş sırasında PDF değişirse sonuç yayımlanmaz. İzleyici aynı girdiyi ilk hatadan bir dakika, ikinci hatadan iki dakika sonra işlemcide yeniden dener. Üç başarısız denemeden sonra dosyanın değişmesini veya izleyicinin yeniden başlatılmasını bekler. Diğer PDF’ler işlenmeye devam eder. Yeni kayıt dizini veya kütüphane yazımı başarısız olursa eski sürüm geri alınır.

Klasör takibi, video kodlama ve doğrulama kuralları yerel Python koduyla çalışır. Çalışma sırasında PDF içeriğini bir çevrimiçi modele gönderen bir adım yoktur. Kurulu modeller ve yerel Ollama gerekir. Yeni araştırma makalelerinin internette keşfi ve program kodunun kendini değiştirmesi bu akışa dahil değildir.

## Araştırmadan seçilen uygulamalar

- [Dasigi ve arkadaşlarının QASPER çalışması](https://aclanthology.org/2021.naacl-main.365/) araştırmacıların sorduğu soruları makale içinde kanıtlarla eşleştiriyor. Burada dinleme dışında kalan ana metin alıntılarını arayabiliyor, sayı ve koşul filtreleriyle daraltabiliyor ve PDF’de ilgili paragrafa geçebiliyorsun.
- [Özetlerde dilsel tutarlılık çalışması](https://aclanthology.org/P10-1056/) gönderme sözcüklerinden önceki cümlenin kaynakta da aynı konumda bulunmasına bakıyor. Geniş özete önceki cümleyi geri getirme, koşulu koruma ve ek pasaj içinde atlama yapmama kararları bu gözlemden yararlanıyor.
- [PaperWave](https://arxiv.org/abs/2410.15023) araştırma makalelerini hareket halindeyken dinlemeyi 11 katılımcıyla inceledi. Kullanıcının bulunduğu ortama göre ne kadar etkileşim kurabildiği değişiyor. Kesintisiz dinleme varsayılan kalıyor. İsteğe bağlı hatırlama molası, pasaj tekrarı ve kaynak metne geri dönüş ek seçenekler.
- [Podcast içinde soru sorma deneyi](https://pubmed.ncbi.nlm.nih.gov/32317122/) acil tıp eğitimi alan 137 katılımcıda iki ila üç hafta sonraki ölçümde özellikle sorulan içerik için yarar bildirdi. Buradaki boşluk doldurma uygulamasının öğrenmeye etkisini ölçmedik. Sorularda gösterilen cevap seslendirilen kaynak cümlenin bir parçasıdır.
- [Pocket Casts’in kaldığı yere dönme davranışı](https://support.pocketcasts.com/knowledge-base/understanding-pocket-casts-logs/) uzun aralardan sonra bir miktar geriye alıyor. Strudy’de isteğe bağlı olarak 30 saniyelik aradan sonra zaman koduyla mevcut cümlenin başına dönülüyor. 30 saniye bir ürün tercihidir.

## Sonuçlar

| Ölçüm | Akıcı dinle | Derin dinle |
|---|---:|---:|
| 11 makalenin toplam süresi | 18 dk 21 sn | 40 dk 35 sn |
| Makalelerde kaynağa bağlanan cümle | 93/93 | 214/214 |
| Makalelerde ses tanıma karakter hata oranı | %1,44 | %1,21 |
| 53 kayıt için toplam süre | 1 sa 23 dk 16 sn | 2 sa 25 dk 51 sn |
| Pasaj ve hatırlama sorusu | 210 | 336 |
| Kaynağa bağlanan cümle | 533/533 | 926/926 |
| Önceki cümleyle aynı paragrafta bitişik cümle | 330 | 597 |
| Ses tanıma karakter hata oranı | %0,677 | %0,691 |
| Dinleme listesinde işaretli cümle | 2 | 5 |

Derin kayıtlarda 590 cümle geçişinin en kısa sessizliği 450 ms, 283 pasaj geçişinin en kısa sessizliği 900 ms. 126 ek pasajın 42’si makalelerde. Dört cümle eksiksiz yazar ve yıl atfı içerdiğinden önceki biçim filtresinde işaretleniyor. Gerekli atıf metinde korunuyor. Seslendirmede yazarın adı ve meslektaşları ifadesi ile yıl okunuyor.

İlk dinlemede bir model adının ve Romen rakamlı iki seçeneğin anlaşılması güçtü. Kısaltma, sayı aralığı ve seçenek okunuşlarını değiştirip sesleri yeniden oluşturduk. Parçalanmış model numaraları, yanlış karakterler ve metne karışmış başlıklar için ek filtreler uygulandı. Tanıyıcının birleşik sözcükleri ayrı yazması gibi belirli yazım farkları uyarı sayısını etkiliyor. Örneğin “anyone” ve “any one” ayrımı tek başına sayı hatası sayılmıyor. Tanınan ham kelimeler ve karakter puanı korunuyor. Tam kayıt ve kısa özette 69 öncelikli ve 193 diğer uyarı kaldı. Bu sayılar insanın duyduğu hata sayısı olarak yorumlanmamalı.

**Kapsam.** Otomatik geniş özette 101 alıntının yanında 66 önceki ve 39 sonraki cümle görünür oldu. 459 ana metin grubunun hepsinde, 69 ek grubunun 53’ünde en az bir bağlantı var. 16 ek için PDF kontrolü gerekiyor. Önceki [40 maddelik geliştirme ölçümünde](coverage.md) otomatik geniş özet 33/40, beş düzenlenmiş metni içeren görünüm 38/40 düzeyinde kaldı. Yeni bağlam satırları bu tek cümle ölçütüne eklenmedi.

Aynı denetimde dinleme sürümleri için beklenen paragraftan herhangi bir cümle seçilen madde sayısı 11’den 14’e, beklenen ifadeleri tek cümlede bulunduran madde sayısı 10’dan 11’e çıktı. Uzun sürüm daha uzun olduğu için bu karşılaştırmadan tek başına seçim kalitesi sonucu çıkmaz. Derin dinleme dışında kalan 1.035 ana metin alıntısına oynatıcıdaki listeden ulaşılabiliyor. Hepsi sayfaya bağlı. 999'unda bir sonraki paragrafın zamanından yararlanarak tam kayıt önizlemesi sunuluyor. Süre, cümlenin ortasından kesilmemesi için paragraf başından itibaren hesaplanır ve sonraki başlığı da içerebilir.

**Uçtan uca sınama.** Ayrı bir klasörde 213 kelimelik İngilizce bir deneme PDF’si işlendi. Beş ana bölüm, sekiz çalışma sorusu, dört M4A dosyası ve bir MP4 üretildi. Kısa test belgesinde ek pasaj bulunamadığı için iki pasaj kaydı aynı içeriği taşıdı. Bozuk PDF ile değiştirme denemesinde yayımlanan 12 dosyanın özet değerleri ve tarihleri aynı kaldı. Orijinal girdi geri getirildiğinde gereksiz üretim yapılmadı. Mevcut kütüphanenin 265 medya dosyasında HTTP aralık isteğiyle okunan baytlar diskteki değerlerle karşılaştırıldı.

## Yerelde yeniden çalıştırma

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
.\produce-all.cmd --verify --gate
& $py -m unittest discover -s reader/tests -q
& $py reader/research/fluency.py
& $py reader/research/coverage_experiment.py
& $py reader/tests/sample_paper.py
```

Son komut yeni bir geçici klasörde gerçek yerel modelleri ve video kodlayıcısını çalıştırır. Mevcut kütüphaneye belge eklemez. [Ses ölçümlerini aç](http://127.0.0.1:8766/output/updated/listening_review.json).
