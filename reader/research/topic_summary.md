# Kapsamlı kitap özeti

15 Aralık 2026 · [Kitabı oku ve dinle](http://127.0.0.1:8766/reader/player/listen.html?id=whole) · [Sonuç bölümüne git](http://127.0.0.1:8766/reader/player/listen.html?id=whole&chapter=conclusions)

## Özet nerede bitiyor?

Kısa sürüm, metin uzunluğunun yaklaşık yüzde 12’sini hedefliyor ve 1.000 kelimeye kadar çıkıyor. Eski oynatıcı bir kitabı ayrı bölümler olarak açıyordu. Okur hem bir bölümün erken bitmesiyle hem de o bölümden sonra kitabın devam etmemesiyle karşılaşabiliyordu.

Yeni kapsamlı sürümde kelime, sayfa veya cümle kotası yok. [BookSum](https://aclanthology.org/2022.findings-emnlp.488/) paragraf, bölüm ve kitap düzeylerinde ayrı özetler sunuyor. Burada her bölümün içeriği kendi içinde seçiliyor, sonra bölümler aynı zaman çizelgesinde bir araya geliyor. [Uzun özetlerde konum yanlılığı araştırması](https://aclanthology.org/2025.naacl-long.442/) ortadaki bilginin gözden kaçabildiğini gösteriyor. Bu nedenle her alt bölümün ana fikri kendi içindeki cümleler karşılaştırılarak belirleniyor.

[LongSumEval ön baskısı](https://arxiv.org/abs/2604.25130) kaynak üzerinden sorularla eksikleri bulma ve yeniden düzenleme yaklaşımını inceliyor. Burada kaynakta adresi belli ifadeler denetim birimi olarak kullanılıyor. Aşağıdaki sayılar bu projedeki ölçümlerden geliyor.

1. Yerel MiniLM ve MS MARCO modelleri ana metindeki uygun cümleleri bölüm içinde sıralar. Daha önce kısa sürüme girmemiş paragraflar da adaydır. Tanımlar, bulgular, açıklamalar, karşılaştırmalar, koşullar ve sonuç için denetlenecek ifadeler seçilir.
2. Önce her bölümün ana fikri alınır. Aynı bölümdeki iki ifade için benzerlik yalnızca aday önerir. Sayılar ve koşullar korunuyorsa yerel DeBERTa modeli bir ifadenin diğerini destekleyip desteklemediğini sınar. Eşdeğerlik kabulü için destek eşiği 0,93’tür.
3. Eksik ifade olduğu sürece kaynak cümleleri eklenir ve kalan liste yeniden hesaplanır. Gerekli öncüller, sorunun devamı ve sınırlayıcı cümleler de eklenir. İlerleme durursa üretim hata verir.
4. Doğrulayıcı ana metni tekrar tarar, son uygun sonuç cümlesini yeniden bulur ve sayfa bağlantılarıyla karşılaştırır. Alıştırmalar, son diyaloglar ve tablo satırları kapanış olarak kullanılmaz. Güvenilir cümle bulunmayan alt bölümler denetim alanında belirtilir.
5. İkinci tarama ilk seçimde atlanmış tanımları, istisnaları, sonuçları ve sayısal karşılaştırmaları arar. MiniLM vektörleri ve farklı bir MS MARCO sorgusu, aynı başlık altında daha önce seçilenlerden uzak paragrafları yeniden değerlendirir. Uygun alıntılar yerlerine eklenir. Açıklama kullanılabilmesi için kaynak bağlantısı, koşullar ve cümle sınırları kontrol edilir. Yerel çıkarım puanı en az 0,90 olmalıdır. Çelişkili sayılar birlikte okunur. Kaynağın ilgili paragrafları aynı ekrandan açılır.
6. Kokoro seslendirir. İlk okumada tanıma farkı varsa sistem yedi hıza kadar deneyip tekrar, eksik son, sayı, birim ve metin hatalarına göre en uygun okumayı seçer. Türkçe örnekler içeren makalede İngilizce ses motoruna fonetik ipuçları verilir. Ekrandaki asıl sözcükler korunur.
7. Başlıklar seslendirilir. Bölümler sırasıyla tek M4A dosyasına eklenir. Zaman çizelgesi, başlık konumları ve kaynak bağlantıları doğrulanır. Kitabın iki eki ayrı dinlenebilir. Dışa aktarılan dosya yeniden açılır ve Wav2Vec2, beklenen metni görmeden her parçayı yazıya döker. Sonuçlar daha sonra beklenen okumayla karşılaştırılır. Ses veya zaman çizelgesi değişirse kontrol yenilenir.

Denetim birimlerini ayrı ayrı izlerken [Pyramid](https://aclanthology.org/N04-1019/) ve [LongEval](https://aclanthology.org/2023.eacl-main.121/) çalışmalarından yararlanıldı. Bu projedeki sayılar yerel testlerin sonuçlarıdır. İnsan değerlendirmesi gerektiren makale puanları hesaplanmadı.

## Thinking, Fast and Slow

| Ölçüm | Sonuç |
|---|---:|
| Giriş, 38 bölüm ve sonuç | 40 kayıt |
| Ana metnin incelenen kısmı | 153.037 kelime |
| Yerel kısa özetlerin toplamı | 17.444 kelime |
| İlk kapsamlı sürüm | 47.701 kelime |
| İkinci taramadan sonra kayıt metni, başlıklar ve ek notlar hariç | 55.242 kelime |
| Bölüm başına aralık | 777–1.972 kelime |
| Yalnızca yazılı sunulan ek notlar | 9 |
| Alt bölüm sayısı | 249 |
| Seçilen kaynak ifadeleri | 1.935 |
| İlk turda karşılanmamış ifadeler | 1.347 |
| Son turda karşılanmamış ifadeler | 0 |
| İkinci taramanın eklediği cümleler | 318 |
| Seslendirilen cümle sayısı | 2.306 |
| Başlıklarla birlikte süre | 5 saat 51 dakika 35 saniye |

Örneğin **Conclusions** bölümünün yerel kısa özeti 569 kelimeyle 29. paragrafta sona eriyordu. Yeni sürüm 1.669 kelimeyle 34. paragrafın sonuna ulaşıyor. İlk taramada açık kalan ifade sayısı her turda 43, 35, 28, 21, 15, 9, 5, 3, 1 ve 0 oldu.

2.306 cümlenin 2.256’sı doğrudan alıntı, 40’ı doğrulanmış açıklama ve 10’u kitabın başka yerlerindeki sözcüklerle karşılaştırılarak düzeltilen PDF metnidir. Birleştirilmiş kitap kaydında 19 sayı ve 7 birim uyarısı var. [Dinleme kontrolünde](http://127.0.0.1:8766/output/updated/quality.html#son-kayit) ilgili saniyeyi açabilirsin.

## Kapsam ölçümünün sınırı

Seçilen ifadelerin tamamına karşılık bulunması, modelin önemli her fikri seçtiğini kanıtlamaz. Doğru biçimde okunamayan formüller, görseller ve tablolar PDF üzerinden kontrol edilmelidir. Kapsamlı sürüm bazı ardışık paragrafları atlayarak ilerler. İhtiyaç halinde cümlenin yanındaki sayfa bağlantısından özgün bağlam açılabilir.

Mevcut 40 soruluk geliştirme kümesi kitap ve makale örneklerini birlikte içeriyor. Soru bazında aynı kaynak paragrafındaki sözcükler kontrol edildi. Seslendirme metni önce 21/40, şimdi 40/40. Ek notlarla birlikte yazılı sürüm her iki denemede de 40/40. Geliştirme sırasında bu örnekler incelendi. Üretimde soru listesi kullanılmıyor.

Son dosyalarda bu sorularla bağlantılı ses aralıklarının 36’sı uyarısız geçti. Diğer dördünü ayrıca dinledim. İki System 2 ifadesi, yüzde 24 ve 28,5 ile 36,9 milisaniye değerleri duyuluyor. Benzer sesler ve sözcüklerin farklı bölünmesi tanımayı etkiledi. Otomatik uyarılar korundu. Diğer kitap bölümlerinden 20 kavramda, ilişkili sözcüklerin aynı pasajda bulunması kontrolü önceki sürümde de yeni sürümde de 20/20 verdi. Bu sözcük kontrolleri bütün ilişkilerin doğru açıklandığını kanıtlamaz.

53 kaydın tamamında ikinci tarama 559 cümle ekledi. 15 not yalnızca yazıda kaldı. Dışa aktarılmış 3.436 ses parçasının 43’ünde uyarı vardı. Harf düzeyindeki tanıma farkı 4.338 / 519.372, yaklaşık yüzde 0,84. Tekrar ya da eksik bitiş alarmı oluşmadı. Ses tanıma modeli de yanılabilir. Özellikle yabancı dil örnekleri ve sayılar için ses ile özgün sayfa birlikte kontrol edilebilir.

## Yeniden ölçüm

Proje kökünde PowerShell ile çalıştırılır.

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
$env:STRUDY_OUTPUT = Join-Path (Get-Location) "output\updated"
.\produce-all.cmd --verify --gate
& $py reader/research/topic_experiment.py
& $py reader/research/book_concepts.py
& $py reader/research/audio_evidence.py --all
& $py reader/research/coverage_experiment.py
& $py -m unittest discover -s reader/tests -q
node --test reader/tests/collection.test.js
```

Tam üretim komutu ve otomatik PDF izleyicisi kapsamlı metni ve sesini hazırlar. Yalnızca metin üreten komutlarda aynı seçim planı kullanılır. Ses dosyaları üretildikten sonra yazılı ve sesli sürümlerin kaynak adresleri yeniden karşılaştırılır.
