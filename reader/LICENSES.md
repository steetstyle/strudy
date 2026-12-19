# Bileşen lisansları

Hepsi yerelde çalışır. Tablo, `setup.ps1` ile kurulan ortamların 2026-12-12 tarihli taramasıdır.

## Modeller (ağırlıklar)
| Bileşen | Kullanım | Lisans |
|---|---|---|
| Ming-3.0-tts-0.5b (inclusionAI) | TTS (ana) | MIT |
| CAM++ konuşmacı gömmesi (Ming içinde) | TTS | Apache-2.0 |
| VoxCPM2 (OpenBMB) | TTS (alternatif) | Apache-2.0 |
| Kokoro-82M (hexgrad) | TTS (hızlı yedek) | Apache-2.0 |
| facebook/wav2vec2-large-960h-lv60-self | Kelime hizalama + kalite kontrolü | Apache-2.0 |

## Ana kütüphaneler
| Bileşen | Lisans |
|---|---|
| pypdfium2 / PDFium | Apache-2.0 / BSD-3 |
| PyTorch, torchaudio | BSD-3 |
| transformers | Apache-2.0 |
| numpy, soundfile, Pillow, inflect | BSD / MIT / MIT-CMU / MIT |
| ffmpeg (Gyan "full" build) | GPL-3 (libx264 içerdiği için) — ayrı bir program olarak çağrılır |

Kasıtlı olarak kullanılmayanlar: PyMuPDF (AGPL), MMS_FA hizalama ağırlıkları (CC-BY-NC), Breeze TTS 2 ve
Fish Audio Drama 3 (ticari olmayan ya da kısıtlı lisans).

## Zayıf copyleft içeren yardımcı paketler
- MPL-2.0: `certifi`, `tqdm`, `orjson` (değiştirilmeden kullanılıyor)
- LGPL: `frozendict` (Ming), `soxr` (VoxCPM), `num2words` (Kokoro)

Bunlar kütüphane olarak içe aktarılıyor; ticari kullanıma engel değil.

## Dikkat: Kokoro yolu
`misaki[en]`, sözlükte olmayan kelimeler için `phonemizer-fork` (GPL-3+) ve espeak-ng (GPL-3)
kullanır. GPL, ürettiğin ses ve videoları kısıtlamaz. Ama bu aracı **yazılım olarak** başkalarına
dağıtacak ya da satacaksan Kokoro motorunu çıkar veya GPL koşullarına uy. Ming ve VoxCPM yollarında
GPL bileşen yok (ffmpeg hariç; ffmpeg'i LGPL bir build ve `h264_nvenc` ile değiştirebilirsin).

## İçerik
Araçların lisansı, okunan kitabın telif hakkını kapsamaz. Telifli bir kitabın sesli ya da video
sürümünü yayınlamak veya satmak için hak sahibinden izin gerekir.
