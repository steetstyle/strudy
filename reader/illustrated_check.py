"""Compare decoded lesson audio with the script. Use only cached Whisper weights."""
import argparse
import re
import subprocess
from pathlib import Path

from common import ffmpeg, read_json, write_json
from quality import distance


def normalized(text, language='tr'):
    if language == 'tr':
        from narrative_numbers import spoken
        from illustrated_paragraphs import pronunciation
        text = pronunciation(text, language)
        # Turkish ASR emits thousands with dots. A decimal such as 0.125
        # must retain its fractional part.
        text = re.sub(r'\b[1-9]\d{0,2}(?:\.\d{3})+\b', lambda m: m[0].replace('.', ''), text)
        text = spoken(text)
    return re.sub(r'[^a-zçğıöşü0-9]', '', text.replace('I', 'ı').replace('İ', 'i').lower().replace('â', 'a'))


def check(folders):
    import numpy as np
    import torch
    from transformers import WhisperForConditionalGeneration, WhisperProcessor

    name = 'openai/whisper-large-v3-turbo'
    device = 'mps' if torch.backends.mps.is_available() else 'cpu'
    processor = WhisperProcessor.from_pretrained(name, local_files_only=True)
    dtype = torch.float16 if device == 'mps' else torch.float32
    model = WhisperForConditionalGeneration.from_pretrained(name, local_files_only=True,
                                                          dtype=dtype).to(device).eval()
    flagged = 0
    for folder in folders:
        lesson = read_json(folder/'lesson.json')
        language = lesson.get('language', 'tr')
        raw = subprocess.check_output([ffmpeg(), '-loglevel', 'error', '-i', str(folder/'video.mp4'),
                                       '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'])
        audio = np.frombuffer(raw, dtype='<f4')
        if abs(len(audio)/16000-lesson['duration']) > .12:
            raise ValueError('Ses süresi uyuşmuyor')
        report = []
        for k in range(0, len(lesson['rows']), 4):
            batch = lesson['rows'][k:k+4]
            pieces = [audio[round(r['start']*16000):round(r['end']*16000)] for r in batch]
            with torch.inference_mode():
                f = processor(pieces, sampling_rate=16000, return_tensors='pt', return_attention_mask=True)
                ids = model.generate(f.input_features.to(device, dtype=dtype),
                                     attention_mask=f.attention_mask.to(device),
                                     language=language, task='transcribe', max_new_tokens=340)
            for row, heard in zip(batch, processor.batch_decode(ids, skip_special_tokens=True)):
                expected = normalized(row['text'], language)
                cer = distance(expected, normalized(heard, language))/max(1, len(expected))
                report.append(dict(start=row['start'], expected=row['text'], heard=heard, cer=cer))
                if cer > .15:
                    flagged += 1
                    print(folder.name, row['start'], row['text'], heard, flush=True)
        write_json(folder/'transcription.json', report)
        print(folder.name, len(report), 'kayıt', flush=True)
    return flagged


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders', type=Path, nargs='+')
    raise SystemExit(int(bool(check(parser.parse_args().folders))))
