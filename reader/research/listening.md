# Akıcı dinleme deneyi

14 Aralık 2026 · 11 makale ve 42 kitap kaydı · İngilizce ses, Türkçe arayüz

[Örnek kaydı dinle](http://127.0.0.1:8766/reader/player/listen.html?id=p03_vaswani2017) · [Kütüphane](http://127.0.0.1:8766/reader/player/library.html) · [İşaretlenen parçalar](http://127.0.0.1:8766/output/updated/quality.html) · [Ölçüm verisi](../../output/updated/listening_review.json)

**Güncelleme** · [Kısa özetin tamamını okuyan sürüm ve yeni ölçümler](completion.md). Aşağıdaki sayılar ilk pasaj seçicisine aittir.

## İlk sürümdeki seçimler

**Akıcı dinle** kısa bir ilk dinleme için hazırlandı. Belgeden seçilmiş İngilizce pasajları sırayla çalar. Makalelerde önce yazarların özetinden cümleler gelir. Ardından uygunsa ana metinden yöntem, kapsam veya sınırlamalarla ilgili pasajlar gelir. Kitapta pasajlar sayfa sırasını izler. Veriyi ve iddianın koşullarını görmek için cümlenin yanındaki sayfa numarasını aç. Bağlam penceresinde cümle vurgulanır. **PDF’de göster** kaynak paragrafına ve eşleştirilebildiyse tam kaydın o bölümüne gider.

**Özeti oku** ile bölüm sırasına göre daha ayrıntılı inceleyebilirsin. **Geniş özet** ve **Kapsam** ekler dahil gözden geçirilecek yerleri gösterir. **Tam ses** ve MP4 önceki sürümleri kullanır. Bu deney önceki kısa özet seslerinin ya da ana kayıtların üzerine yazmadı.

## Araştırmadan uygulamaya

- [Fok ve arkadaşları, Scim](https://openreader.semanticscholar.org/Scim) önem, çeşitlilik ve kullanıcının farklı içerik türlerine erişimi üzerine çalışıyor. Burada makalenin konu, sonuç, yöntem ve kapsamını ayrı atlanabilir pasajlara ayırdım. Etiketler otomatik seçildiği için bölümün işlevini yaklaşık gösterir.
- [Choi ve arkadaşları, Decontextualization](https://aclanthology.org/2021.tacl-1.27/) tek başına gösterilen bir cümlenin anlamı için önceki metnin önemli olabileceğini gösteriyor. Önceki cümleye bağlanan başlangıçları, yarım atıfları ve bozulmuş formülleri taradım. Yakın cümleleri birlikte tuttum. Modelin yeni bir olgu yazmasına gerek kalmadan paragrafı açabilmek için tam cümle, karakter konumu ve PDF satır kutularını kaydettim.
- [Sugai, Yamane ve Kanzaki](https://www.jstage.jst.go.jp/article/arele/27/0/27_97/_article/-char/en) İngilizce öğrenen Japon katılımcılarda farklı hızları ve durakları sınadı. Bir alt gruptaki 450 ms sonucu bu deney için başlangıç değeri oldu. Pasajlar arasındaki 900 ms proje tercihidir. Bu sürelerin her dinleyen için en iyi seçenek olduğunu gösteren bir kullanıcı deneyi yapmadım.
- [DAISY okuma uygulaması gereksinimleri](https://daisy.github.io/reading-apps-ux-reqs/requirements/published/FINAL-20251031/) cümle düzeyinde hareket etmeyi ve işaretlere dönmeyi destekler. Kesintisiz dinleme, cümlede durma, tekrar ve işaretler eklendi. Tarayıcı işaretleri dinleme sürümlerine göre ayırır. Akıcı dinle ekranı ayrıca pasaj sonunda durabilir veya bir sonraki kayda geçebilir.
- [Mujahid ve arkadaşları](https://aclanthology.org/2026.acl-long.1472/) uzun belge özetlerinde otomatik doğruluk puanlarının sınırlarını inceliyor. Kapsam, alıntı eşleşmesi, içerik soruları, ses tanıma ve gerçek sessizlik burada ayrı ölçüldü.

## Dinleme sonucu

MiniLM ve MS MARCO yerelde ilgili pasajları sıraladı. Kokoro `af_heart` her cümleyi ayrı seslendirdi. Wav2Vec2 zamanlamayı ve ses tanıma metnini üretti. Yüksek metin farkı, sayı, kesilme veya tekrar şüphesinde farklı okuma hızları denendi. Biçim ve anlam açısından hassas birkaç sayı, kısaltma ve tarih için okunacak metin ayrıca düzenlendi. Örneğin yıl ile bağlam uzunluğu olarak yazılan dört basamaklı sayılar farklı okunuyor.

| 11 makalede ölçülen | Kısa özet | Akıcı dinleme |
|---|---:|---:|
| Toplam süre | 60 dk 25 sn | 18 dk 21 sn |
| Ortanca kayıt süresi | 5 dk 19 sn | 1 dk 32 sn |
| Cümle sayısı | 249 | 93 |
| Kaynakta aynen bulunan cümle | 249 | 93 |
| Kaynakta da bir önceki cümlenin hemen ardından gelen cümle | 12 | 58 |
| Önceki cümleyle bağ kurulamadığında başvuru sözüyle başlayan cümle | 29 | 1 |
| Biçim filtresine takılan cümle | 35 | 0 |
| Ses tanıma karakter hata oranı | %2,37 | %1,44 |

Akıcı sürümün 53 kaydı toplam **1 saat 23 dakika 16 saniye**. 210 pasaj ve 12.395 kelimeden oluşuyor. 533 cümlenin her biri çıkarılmış kaynak paragrafında bulundu. 330 cümle önceki cümlesiyle kaynakta da bitişik. Kısa özette bu sayı 999 cümlenin 35’i. Farklı uzunlukta ve içerikte metinler karşılaştırılıyor. Süre azalması daha az içerik sunulduğunu da yansıtıyor. Karakter hata oranının azalmasını tek başına daha iyi telaffuz veya daha iyi anlama kanıtı saymadım.

Sesler baştan sona 16 kHz tek kanala çözüldü. Her 10 ms pencere için ortalama kare düzeyi −55 dBFS altındaki en uzun kesintisiz sessizlik ölçüldü. Yeni seslerde 323 cümle arasında en kısa sessizlik 450 ms ve 157 pasaj arasında 900 ms çıktı. Ölçüm 1× hızda belirtilen iki cümle sınırı arasını kapsıyor. Doğal konuşmadaki ek durakları ve cihaz gecikmesini ölçmüyor.

### Hangi deneme kaldı?

- Birinci denemede yalnızca PaLM okunuşunu değiştirmek, GSM8K geçen cümlede ses tanımanın sekiz sayısını kaçırmasını çözmedi. Harflerle sayı arasına kısa bir durak koyunca aynı cümlede sekiz algılandı. O cümlenin karakter hata oranı ilk %2,91 değerinden %1,66’ya indi. İkinci okuma biçimi kaldı.
- Önceki 7.621 ses parçasında 477 uyarı vardı. Birim karşılaştırmasında yalnızca “per cent” ve “percent” yazımları eşleştirilince 194 gereksiz uyarı kalktı. Öncelikli 69 parça ile diğer 214 parça ayrı gösteriliyor. Ham tanıma metinleri ve karakter puanları korundu.
- Yeni 533 cümlede ayrıca yedi uyarı var. Altısı kitapta, biri Pope ve arkadaşlarının makalesinde milisaniye ifadesinde. Otomatik tarama özel adları, birleşik sözcükleri ve birimleri karıştırabilir. [Kontrol listesinde](http://127.0.0.1:8766/output/updated/quality.html) süreye tıklayarak dinleyebilirsin. Tüm sesler insan tarafından dinlenmedi.

## Özetin kapsamı

| Otomatik geniş görünüm | Önce | Sonra |
|---|---:|---:|
| Bağlantılı ana metin grubu | 458/459 | 459/459 |
| Bağlantılı ek grubu | 49/69 | 53/69 |
| Modelin kısalttığı cümleler | 97 | 86 |
| 40 maddelik geliştirme kontrolü | 33/40 | 33/40 |

Vaswani makalesinin 5.3 bölümünde denklemi takip eden açıklama ile adım sayısı aynı kaynak paragrafından gösteriliyor. Wei makalesindeki dört soru, örnek istem listesiyle karıştırıldığı için daha önce atlanıyordu. Koşul, ihtimal ya da karşılaştırma yönü kaybolabilecek 11 kısaltma yerine alıntı gösteriliyor. 16 ek grup için PDF kontrolü gerekiyor. Kısa otomatik sürümde 458/459 ana metin grubu temsil ediliyor. Akıcı dinleme seçilmiş pasajlar sunduğu için geniş özetin kapsam sayıları ona uygulanamaz.

[Önceki deneyin ölçütleri ve 40 madde](coverage.md) geçerli. Eşleşme için beklenen sözcüklerin tek cümlede ve belirli paragrafla bağlantılı bulunması gerekiyor. Aynı bilgiyi eş anlamlı sözcüklerle veren cümleler de kaçabilir. Bu kontrol farklı belgelerdeki doğruluk olasılığını göstermez.

## Yeniden ölçme

Proje kökünde çalıştırılabilir.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
.\produce-all.cmd --verify
& $py -m unittest discover -s reader/tests -q
& $py reader/research/fluency.py
& $py reader/research/coverage_experiment.py
```

Ölçüm betiği kaynak metni, cümle zamanlarını ve çözülen sesleri karşılaştırır. Yeni cümleler için kaynak eşleşmesi eksikse veya iki kayıt arasında 300 ms altına düşen sessizlik bulunursa hata verir. Hız, devam noktası, kayıt türü, kaynak bağlantısı ve işaretler tarayıcıda ayrıca denendi. Yerel sunucu üzerinden 212 medya dosyasının her birinin ortasından okunan 64 bayt diskteki karşılığıyla eşleşti.

