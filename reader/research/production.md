# Yerel üretim sonuçları

Bu rapor ilk üretime aittir. [14 Aralık dinleme deneyinde](listening.md) 53 yeni ses dosyası ve güncellenmiş kapsam ölçümleri bulunuyor.

13 Aralık 2026 tarihli üretim 11 makale ve 42 kitap kaydını kapsıyor. [Kütüphane](http://127.0.0.1:8766/reader/player/library.html) her kaydın otomatik sürümünü açıyor. [Dinleme kontrolü](http://127.0.0.1:8766/output/updated/quality.html) işaretlenen parçaları doğrudan çalıyor. Sunucuyu yeniden başlatmak için [kullanım kılavuzuna](../README.md) bak.

| Çıktı | Hazır kayıt | İçerik veya toplam süre |
|---|---:|---|
| Kısa ve geniş özet | 53 | Kısa metinlerde 26.288 kelime |
| Çalışma soruları | 53 | 418 açık uçlu soru ve 451 boşluk doldurma |
| Kısa özet sesleri | 53 | 3 saat 18 dakika 41 saniye |
| Tam metin sesleri | 53 | 31 saat 49 dakika 9 saniye |
| Kelime vurgulu 1080p MP4 | 53 | 28 saat 59 dakika 17 saniye |

159 medya dosyası 7,24 GiB yer kaplıyor. Bu sayıya önbellek, PDF’ler, sayfa görüntüleri ve alternatif sürümler dahil değil. Oynatıcı, 44 ana kaydı ve videosunu `output` altından, diğer 9 kaydı `output/updated` altından açıyor. Her dosyanın yolu `output/updated/media.json` içinde bulunuyor. Her iki klasör de gerekli.

## Nasıl üretildi?

MiniLM ve MS MARCO ile kaynak cümleler seçildi. Yerel Qwen3 1.7B sorular ve kısaltmalar üretti. DeBERTa ve metin kontrollerinden 97 kısaltma geçti. Kısa özetler kaynaktan seçilmiş alıntılardan oluşuyor. Beş düzenlenmiş özet korundu. Otomatik sürümleri ayrı dosyalarda. [Kapsam deneyinde](coverage.md) 459 ana metin grubundan 458’i ve 69 ek grubundan 49’u otomatik geniş özette en az bir kaynak bağlantısı aldı. Vaswani ve arkadaşlarının 5.3 Optimizer bölümü ile 20 ek grup için PDF’ye bakmak gerekiyor. Bir bağlantı, bölümün her ayrıntısının aktarıldığını göstermez.

Kokoro kısa özetleri ve 8 ana kaydı seslendirdi. Diğer ana kayıtlarda Ming (42) ve VoxCPM (3) kullanıldı. Geniş özet okuma görünümünde sunuluyor. Tam metin sesi ayrıştırılan okuma metnini izliyor. Formüllerin yerleşimi ve tablo hücreleri için özgün PDF gerekli. Video, oynatıcının varsayılan tercihine göre metin içi atıfları ve kaynakçayı atladığı için ana sesten daha kısa.

## Kontroller

- `.\produce-all.cmd --verify` tüm kayıtlarda çıktıların varlığını, süreleri, görüntü boyutunu ve başta, ortada, sona yakın konumlarda çözülen örnekleri doğruladı. `.\produce-all.cmd --cpu` ikinci çalıştırmada tüm kayıtları güncel buldu.
- Bu üretim için ayrıca FFmpeg ile 159 dosyanın ses akışları baştan sona çözüldü. MP4’lerde görüntü paketleri de dosya boyunca okundu. Yerel sunucudan her dosyanın ortasında istenen 64 bayt diskteki veriyle eşleşti. 27 otomatik test geçti.
- 7.621 ses parçasında 69 öncelikli uyarı ve 408 sayı, birim veya dil uyarısı var. Otomatik uyarılar dinleme sırasını belirlemeye yardımcı olur. Eski kayıtlarda sayı ve birim kontrolleri sınırlı. Kayıtların tamamı insan tarafından dinlenmedi.
