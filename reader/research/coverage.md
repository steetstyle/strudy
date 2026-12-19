# Yerel özetleme ve kapsam deneyi

13 Aralık 2026 · [Oynatıcıda otomatik hazırlanan bir makaleyi aç](http://127.0.0.1:8766/reader/player/?id=p05_shi2022) · [Kullanım](../README.md) · [Ölçümü tekrarla](coverage_experiment.py)

## Hangi bilginin atlandığını nasıl anlarız?

Önemli bilgileri yalnızca yazılmış özete bakarak ararsak hiç seçilmemiş bir deneyden veya istisnadan haberimiz olmaz. Strudy önce kaynak metnin kendi başlıklarından ve paragraf gruplarından bir liste çıkarır. Kısa özeti bu listeyle karşılaştırır. Geniş özette ek cümleler yer alır. Güvenilir cümle çıkmayan kısımlar için **PDF kontrolü** düğmesi sunulur. Her bölümden bir cümle almak, her önemli ayrıntıyı kapsamak anlamına gelmez.

### Çalışmaların uygulamaya etkisi

- [RoSE](https://aclanthology.org/2023.acl-long.228/) özet içeriğini ince anlam birimleriyle değerlendiriyor. Burada ayrı bilgileri sınayan küçük bir soru kümesi hazırladık. İnsan değerlendiricilerin anlamsal puanlarını yeniden üretmiyoruz.
- [QuestEval](https://aclanthology.org/2021.emnlp-main.529/) kaynak ve özet arasında soru cevap yoluyla değerlendirme yapıyor. Strudy’de kaynakta seçilen noktaların özette karşılığı aranıyor. Ters yönde, özet cümlesi özgün metne bağlanıyor. Bu uygulama QuestEval puanı hesaplamıyor.
- [ACLSum](https://aclanthology.org/2024.naacl-long.371/) araştırma sorunu, yaklaşım ve sonuç ayrımını inceliyor. [FacetSum](https://aclanthology.org/2021.acl-short.137/) bilimsel özetleri amaç, yöntem ve bulgular gibi yönlere ayırıyor. Burada yalnızca makalenin girişine yaslanmamak için bölüm bazında seçim yapılıyor. Karşılaştırma koşulları ve sınırlamalar ayrıca aranıyor.
- [FABLES](https://arxiv.org/abs/2404.01261) uzun kurgu kitaplarında otomatik doğruluk değerlendirmesinin sınırlarını inceliyor. Bu sonuçlar bu kütüphanedeki kurgu dışı kitaba doğrudan genellenemez. Model kararlarının yanına özgün cümleyi ve sayfa konumunu koymamızın nedenlerinden biri bu belirsizlik.

## Sistem ne yapıyor?

1. Başlıkları ve uzun metinlerde paragraf gruplarını belirliyor. Kaynakçadan sonraki ekleri ayrı tarıyor. Görsel, tablo, soru örneği ve denklem ağırlıklı alanlarda metin çıkarımı eksik kalabilir.
2. [MiniLM](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) cümlelerin bölümle ilgisini karşılaştırıyor. [MS MARCO](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) başlık ve cümleyi birlikte değerlendiriyor. Ek seçim kuralları nicel sonuçları, karşılaştırma koşullarını, örnekleri, birbirini tamamlayan tanımları ve sınırlamaları arıyor. Kısa otomatik metinde doğrudan alıntı kullanılıyor.
3. [Qwen3 1.7B](https://ollama.com/library/qwen3:1.7b) ana metinde seçilen bölüm cümlesini alıp [yapılandırılmış çıktı](https://docs.ollama.com/capabilities/structured-outputs) ile soru ve kısa yanıt öneriyor. Sorunun sözcük, benzerlik ve sayı kontrolleri yanıtın kontrollerinden ayrı. Çalışma kartında yanıt olarak özgün cümle gösteriliyor.
4. Geniş özete girecek kısaltma için sayı, olumsuzluk, belirsizlik, yön, terim örtüşmesi ve benzerlik kontrolü uygulanıyor. [DeBERTa](https://huggingface.co/cross-encoder/nli-deberta-v3-small) özgün cümlenin öneriyi destekleyip desteklemediğini inceliyor. Modelin destek puanının en az 0,90 ve MiniLM benzerliğinin en az 0,76 olması gerekiyor. Terimlerin öneride en az %65’i, kaynakta en az %55’i iki metinde ortak olmalı. Bu eşikler geliştirme tercihidir. Puanlar olgusal doğruluk olasılığı olarak yorumlanmamalı.
5. Kısaltma kontrolleri geçmezse alıntı korunuyor. Özet ile kaynak noktası arasında yaklaşık eşleşme için aynı kaynak paragrafı, uyumlu sayılar ve en az 0,70 benzerlik aranıyor. Yaklaşık eşleşen bilgi de denetlenebilsin diye geniş özette ayrıca gösteriliyor. Uyuşmayan sonuçlar uyarı ve kaynaklarla sunuluyor.

## İlk kütüphane deneyi

Bu bölüm 12 kaydın üretken modelle işlendiği ilk karşılaştırmayı anlatıyor. Daha sonra 53 kayıt da aynı aşamalardan geçti. [Yerel kütüphanede](http://127.0.0.1:8766/reader/player/library.html) beş düzenlenmiş metnin otomatik karşılığı da ayrı olarak bulunuyor.

Kütüphanenin 11 makalesi ile 42 kitap kaydı işlendi. Ana metinde 459 bölüm veya paragraf grubu belirlendi. Mevcut kısa özetlerde 436, geniş görünümde 459 grup için en az bir bağlantı var. Eklerde 69 grubun 49’unda alıntı bulunuyor. Kalan 20 grubun PDF’de incelenmesi gerekiyor. Bu sayım yalnızca çıkarıcının bulduğu grupları kapsıyor.

İlk deneyde tüm kayıtlarda yerel kodlayıcılar çalıştı. 11 makalede ve kitabın ilk bölümünde ayrıca Qwen ve DeBERTa çalıştı. Bu 12 kayıtta 144 soru ve kontrolleri geçen 40 kısaltma saklandı. Diğer 41 kitap kaydında önce alıntı ve boşluk doldurma yöntemi kullanıldı.

## Tam otomatik üretim

Bu bölüm ilk toplu çalıştırmayı gösterir. 14 Aralık güncellemesinde geniş görünümde 459 ana metin grubuna ve 53 ek grubuna bağlantı sağlandı. [Güncel deney sonuçlarını aç](listening.md).

İkinci çalıştırmada 53 kaydın tamamı yerel kodlayıcılar, Qwen ve DeBERTa ile işlendi. 418 açık uçlu soru, 451 boşluk doldurma kartı ve denetimlerden geçen 97 kısaltma var. Kısa otomatik özetlerde toplam 26.288 kelime bulunuyor. Geniş görünümde saptanan 459 ana metin grubunun 458’inde ve 69 ek grubunun 49’unda bağlantı var. Vaswani ve arkadaşlarının makalesindeki 5.3 Optimizer bölümü ile 20 ek otomatik sürümde PDF kontrolü gerektiriyor. İlk deneyde düzenlenmiş metnin verdiği ek bağlantı sayesinde bir ana metin grubu daha temsil ediliyordu.

### İlk sürümde 40 bilgi için karşılaştırma

Sonraki sürümde otomatik geniş özet ve oynatıcı görünümü aynı geliştirme kümesinde **40/40** aldı. [İkinci tarama, temiz dizinde tekrar üretim ve sınırlar](completion.md)

| Ölçülen sürüm | Kısa | Geniş |
|---|---:|---:|
| Önceki oynatıcı | 18/40 | — |
| Önceki metinler olmadan tamamen otomatik üretim | 25/40 | 33/40 |
| Beş düzenlenmiş kısa özeti koruyan önceki oynatıcı | 26/40 | 38/40 |

[Kontrol kümesi](../tests/coverage_reference.json) 11 makale ve kitabın ilk bölümünden elle seçilmiş 40 sorudan oluşuyor. Yalnızca deney betiği bu dosyayı okuyor. Üretim akışı soruları, doğru yanıtları veya elle işaretlenmiş paragrafları kullanmıyor. Geliştirme sırasında bu sorulara bakılarak algoritma değiştirildiği için başka belgelerde aynı puanı bekleyemeyiz.

Bir madde sayılabilmek için gösterilen tek cümlenin beklenen paragrafı kaynak göstermesi ve belirlenmiş ifadelerin hepsini içermesi gerekiyor. Açılmamış alıntılar sayılmıyor. Eş anlamlı ifadeler ve iki ayrı cümleye dağılan yanıtlar kaçabilir. Beklenen kelimeler yanlış bir cümlede de bir araya gelebilir. Geniş görünüm daha uzun olduğundan fazla ayrıntı içermesi de ölçümü etkiler.

Örneğin otomatik sürümde Fransızca çeviri puanının farklı aktarıldığı iki yer uyarıyla birlikte gösteriliyor. Ölçüm aynı cümlede iki sayı ile tablo atfı istediğinden bu maddeyi saymıyor. Kitapta sözcük okuma alışkanlığının göreve etkisi ve eşit uzunluktaki çizgilerin farklı görünmesi güncel oynatıcıda da ifade kontrolünden geçmiyor. Bu örnekler tam kapsam iddiası yerine özgün kaynağa dönmeyi gerektiriyor.

### Yeniden çalıştırma

```powershell
$py = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
& $py reader\setup_summary.py --check
& $py reader\research\coverage_experiment.py
& $py -m unittest discover -s reader/tests -v
```

Deney betiği kayıtlı özetleri ve kaynak listelerini kullanır. Önceki otomatik özetler için `summary.baseline.json` gereklidir. Korunan beş düzenlenmiş kayıtta eski ve güncel kısa metin aynıdır. Otomatik sütunlar kaynak listesinden kısa özeti yeniden seçer ve geniş metindeki görünür cümleleri sayar. Model çalıştırmadan, kayıtları değiştirmeden karşılaştırma yapılabilir.

Kontrol için 12 kaydın yalnızca PDF’den çıkarılmış metin ve yerleşim dosyaları boş bir çıktı dizinine kopyalandı. Önceden yazılmış özetler olmadan, yerel model önbelleğiyle çalışan üretim de 25 ve 33 eşleşme verdi. Üretim kodu [local_summary.py](../local_summary.py) içinde, oynatıcı [study.js](../player/study.js) içindedir.
