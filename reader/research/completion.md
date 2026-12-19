# Geniş özeti yeniden denetleme ve kesintisiz okuma

15 Aralık 2026 · [Kütüphane](http://127.0.0.1:8766/reader/player/library.html) · [Geniş özet](http://127.0.0.1:8766/reader/player/?id=p03_vaswani2017&local=1&notes=detail) · [Matris açıklamasını dinle](http://127.0.0.1:8766/reader/player/listen.html?id=p03_vaswani2017&t=134.39)

## Kapsam nasıl değişti?

| Sürüm | Önce | Sonra |
|---|---:|---:|
| Otomatik geniş özet | 33/40 | **40/40** |
| Beş düzenlenmiş kısa özeti koruyan geniş görünüm | 38/40 | **40/40** |
| Otomatik kısa özet | 25/40 | 25/40 |
| Beş düzenlenmiş kaydı içeren kısa görünüm | 26/40 | 26/40 |

[Deneyde](coverage_experiment.py) bir madde için beklenen kaynak paragrafının ve aranan ifadelerin tek bir görünür kayıtta bulunması gerekiyor. [40 soruyu](../tests/coverage_reference.json) ve puanlama betiğini değiştirmedik. Bu örnekleri geliştirirken incelediğimiz için sonuç, yeni bir PDF'de eksiksiz özet garantisi vermez. Eş anlamlı ifadeler, koşullar ve çelişkiler elle de incelenmeli.

[Baştan üretim deneyi](resummarize.py) 11 makale ve bir kitap bölümünün yalnızca çıkarılmış metnini ayrı bir klasöre kopyalıyor. Eski özetler ve ölçüm soruları olmadan yerel seçimi, yazımı ve denetimi çalıştırıyor. Kurulu modeller ve aynı girdiye ait yerel Qwen yanıt önbelleği kullanılabiliyor. Değerlendirme girdileri üretim bittikten sonra açılıyor. Bu koşulda da otomatik geniş özet 40/40, kısa özet 25/40 aldı.

## Eksikleri yerel modeller nasıl buluyor?

1. [İlk aşama](../local_summary.py) metni bölümlere ayırıyor. MiniLM ve MS MARCO kaynak cümlelerini seçiyor. Yerel Qwen soru ve kısaltma öneriyor. DeBERTa ve sayı, olumsuzluk, kapsam kontrolleri önerileri eliyor.
2. [İkinci tarama](../refine.py) kaynakta ölçüm, karşılaştırma, koşul ve somut örnek adayları arıyor. MS MARCO her bölümde ilgili adayları sıralıyor. MiniLM anlamca yakın özet kayıtlarını buluyor. DeBERTa bu kez özette görünen cümlenin kaynak bilgisini destekleyip desteklemediğini inceliyor.
3. Eksik bilgi için doğrudan alıntı ve PDF konumu ekleniyor. Kısaltma bağlam kaybettirmişse özgün cümle geri geliyor. Her turda bölüm başına en çok bir ekleme yapılıyor. İlerleme durunca veya dört tur tamamlanınca tüm seçili adaylar tekrar taranıyor. Kalanlar varsa **Kapsam** sekmesinde açılabiliyor.
4. İngilizce açıklama kuralları tanımlı karekök değişkenlerini, karşılaştırma sayılarını ve bazı örtük ifadeleri açıyor. Yakın bir karşıtlık varsa aynı paragraftaki devamı gösteriliyor. Metindeki sayılar korunmalı, açıklama yeniden üretilebilmeli ve yerel anlam desteği en az 0,90 olmalı. Bu puan bir doğruluk olasılığı değildir.
5. Aynı veri kümesi, görev ve ölçütte iki ayrı sonuç saptanırsa, iki sayının metindeki yerleri ve varsa ilgili ölçütün tablosundaki eşleşme birlikte sunuluyor. Örneğin İngilizce-Fransızca çeviride metinde 41,8 ile 41,0, Tablo 2'de 41,8 var. Yazılım doğru sayıyı seçmiyor. Kullanıcı üç kaynağı doğrudan açabiliyor.

53 otomatik kayıtta 706 adaydan 562'si ayrıntılı denetime seçildi. İlk taramada karşılığı bulunamayan 344 aday için 339 yeni alıntı eklendi ve 5 kısaltmanın özgün metni geri geldi. 12 ifade açıklığa kavuşturuldu. Son taramada bu 562 adayın içinde açık kalmadı. Geniş özet uzadı. Kaynakta aday olarak seçilmeyen ayrıntılar, tablo sütunları, denklemler ve görsel içerik bu sayılara dahil değil. 53 otomatik ve 5 düzenlenmiş kaydın kısa özetleri ile mevcut zamanlamaları korundu.

## Dinleme

Eski seçici örnek makalede yedi cümle alıyor, 68,26 saniyede Q matrisinde bitiyordu. PDF'deki ayrı yazılmış `V .` ifadesi devam cümlesini eliyordu. [Yeni seçici](../flow.py) otomatik kısa özetin her cümlesini kaynak paragrafıyla eşleştiriyor. Matrisleri birbirine bağlayan cümleleri, bazı tanımları ve sonuçları ekliyor. Model sürümünün ortasındaki ayrılmış ondalık işaretini de denetliyor. Akıcı dinleme, geniş özetteki bütün notları seslendirmiyor.

Örnek kayıtta 23 kısa özet cümlesinin tamamı ve ek bağlamla birlikte 31 seslendirme birimi var. Q 2:14'te, K ve V 2:22'de, ölçekleme 2:26'da geliyor. Kayıt 5:05'te sonuç bölümünde sona eriyor. **Kesintisiz** modda akış sürüyor. Cümle veya pasaj sonunda durma, tekrar ve hatırlama molaları kullanıcının seçimine bağlı.

### Son kayıtların ölçümü

| Ölçüm | Akıcı dinle | Derin dinle |
|---|---:|---:|
| Kontrol edilen kayıt | 53 | 53 |
| Otomatik kısa özetle eşleşen cümle | 999/999 | 999/999 |
| Kaynakta bulunan seslendirme birimi | 1.453/1.453 | 1.817/1.817 |
| Pasaj sayısı | 549 | 667 |
| Toplam süre | 4 sa 8 dk 14 sn | 5 sa 4 dk 2 sn |
| En kısa cümle arası sessizlik | 450 ms | 450 ms |
| En kısa pasaj arası sessizlik | 900 ms | 900 ms |
| Otomatik ses tanıma karakter farkı | %0,749 | %0,766 |
| Kesilme, tekrar veya hizalama uyarısı | 0 | 0 |
| Sayı veya birim uyarısı | 19 | 19 |

Bir seslendirme birimi bazen bitişik birkaç cümle içeriyor. İki kayıtta da bulunan uyarıların 13'ü sayı, 6'sı birim eşleşmesiyle ilgili. Örneğin ses tanıyıcı İngilizcedeki “two” ve “too” gibi eş sesli kelimeleri karıştırabiliyor. [İnceleme listesi](http://127.0.0.1:8766/output/updated/quality.html) ve [ölçüm dosyası](../../output/updated/listening_review.json) ayrı ayrı açılabilir. Önceden üretilmiş kısa özet sesinde 300 ms altındaki bir geçiş duruyor. Yeni Akıcı ve Derin kayıtlarda bu eşikten kısa geçiş yok. Bütün sesleri insan kulağıyla dinlemedik.

Derin sürümde 52 kayda 118 ek pasaj eklendi. Örnek makalede bağımsız ek pasaj bulunamadığı için oynatıcı yalnızca Akıcı dinle bağlantısını gösteriyor. Eski işaretleri taşımak için aynı paragraf, karakter konumu ve cümle arandı. Akıcı dinle için 533/533, Derin dinle için 776/926 konum eşleşti. Eşleşmeyen 150 eski konum için tahmini bir cümle seçilmedi. Tarayıcıdaki eski işaretler silinmedi.

### Doğrulama sınırları

53 kayıtta ana metnin 459 grubuna ve 69 ek grubunun 53'üne en az bir bağlantı var. **16 ek grup PDF incelemesi gerektiriyor.** Ekler ve tablolar, ana metindeki 562 adayın hesabına dahil değil.

57 otomatik test geçti. 40 maddelik değerlendirme ayrı çalıştırıldı. Yeni yapıda birden çok kaynağa dayanan karşılaştırmalar için her alıntı ve puan, genişletilmiş açıklamalar için tam kaynak aralığı, sayı eşitliği ve dönüşüm denetlendi. Önceki model kısaltmalarının kontrolleri de korundu.

Üç küçük sentetik metinde ilk taslakta yer almayan yedi ölçüm ve koşul yerel modellerle bulundu. Ayrıca deneme PDF'sinde tam ses, kısa özet sesi, iki dinleme sürümü ve video üretildi. Bozuk girdi mevcut yayını değiştirmedi. Asıl dosya geri geldiğinde aynı çıktı yeniden üretilmedi. Yayında 265 medya dosyasının orta bölümüne HTTP isteği gönderildi ve dönen baytlar diskle eşleşti. Tarayıcıda Q'dan K ve V'ye kendiliğinden geçiş, sonuç bölümünün son cümlesi, bitiş ve yeniden başlatma denendi.

## Araştırmadan alınan kararlar

- [Xu ve arkadaşları, 2024](https://aclanthology.org/2024.emnlp-industry.4/) kaynak ifadeleriyle yönlendirmenin kapsama katkısını ve doğrulukta her modelde aynı etkiyi göstermediğini inceliyor. Bu nedenle seçimi ve kabul kontrolünü ayrı tuttuk.
- [QAFactEval, 2022](https://aclanthology.org/2022.naacl-main.187/) soru-cevap ve anlamsal destek ölçümlerinin birbirini tamamlayabildiğini gösteriyor. Burada sabit soru kümesi, anlam denetimi ve alıntı eşleşmesi ayrı raporlanıyor. QAFactEval puanı hesaplanmıyor.
- [RARR, 2023](https://aclanthology.org/2023.acl-long.910/) iddialara kanıt bulma ve önceki metni olabildiğince koruyarak düzeltme yaklaşımını inceliyor. Strudy'de arama, kullanıcının yerel kaynağıyla sınırlı.

## Yeniden çalıştırma

Proje dizininde PowerShell üzerinden çalıştırılabilir. Son iki komut mevcut sesleri çözüp ölçer.

```powershell
$python = "$env:USERPROFILE\.strudy\main\Scripts\python.exe"
$env:HF_HUB_OFFLINE = "1"
& $python reader/research/coverage_experiment.py
& $python reader/research/resummarize.py
& $python -m unittest discover -s reader/tests -q
& $python reader/tests/sample_paper.py
.\scripts\produce-all.cmd --verify --gate
& $python reader/research/fluency.py
```
