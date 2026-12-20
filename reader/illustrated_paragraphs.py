"""MLX paragraph narration with resumable clips and one consistent synthetic speaker."""

from pathlib import Path
import hashlib
import json
import re
import sys
import time

VOICE = (
    'A native Turkish female science audio book narrator in her mid thirties, rich warm velvety lower '
    'register, gentle smile and thoughtful curiosity, unhurried conversational pace, clear soft Istanbul '
    'diction, intimate dry studio recording'
)
SAMPLE = (
    'Şimdi bir düşün. Bir cümlenin sonuna geldiğinde, başındaki kelimeyi nasıl hatırlıyorsun? '
    'İşin güzel tarafı, bu bağlantıyı görebiliyoruz.'
)


def blocks(chapter):
    for p in chapter['paragraphs']:
        text = p['speech'].replace(';', ',').replace(':', ',')
        buf = ''
        for sent in re.split(r'(?<=[.!?])\s+', text):
            while len(sent) > 365:
                cut = sent.rfind(' ', 0, 365)
                if cut <= 0:
                    cut = 365
                if buf:
                    yield dict(p, speech=buf)
                    buf = ''
                yield dict(p, speech=sent[:cut])
                sent = sent[cut:].strip()
            if len(buf + ' ' + sent) > 365 and buf:
                yield dict(p, speech=buf)
                buf = ''
            buf = (buf + ' ' + sent).strip()
        if buf:
            yield dict(p, speech=buf)


def clip(work, text):
    return work / (hashlib.sha256((VOICE + SAMPLE + text).encode()).hexdigest() + '.wav')


def speak(work, language='tr'):
    import mlx.core as mx
    import numpy as np
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load

    model = load(snapshot_download('mlx-community/VoxCPM2-4bit', local_files_only=True))
    ref = work / 'narrator.wav'
    mx.random.seed(102)
    if language == 'tr':
        sample, profile = SAMPLE, VOICE
    elif language == 'en':
        sample = "Think about the last sentence you heard. How did you make sense of it? Let's explore that together."
        profile = 'A warm English science podcast narrator, natural, curious and thoughtful, unhurried, clear articulation.'
    else:
        sample = json.loads((work / 'final-0000.json').read_text())['paragraphs'][0]['speech'][:160]
        profile = f'A warm native {language} science podcast narrator. Curious, natural, unhurried.'
    voice = next(
        model.generate(text=sample, inference_timesteps=14, cfg_value=2.1, max_tokens=280, instruct=profile)
    )
    sf.write(ref, np.asarray(voice.audio).flatten(), voice.sample_rate)
    count = len(json.loads((work / 'parts.json').read_text()))
    for i in range(count):
        path = work / f'final-{i:04}.json'
        deadline = time.monotonic() + 900
        while not path.exists():
            if time.monotonic() > deadline:
                raise TimeoutError(path)
            time.sleep(2)
        for j, p in enumerate(blocks(json.loads(path.read_text()))):
            text = p['speech']
            dest = clip(work, text)
            if dest.exists():
                continue
            for n in range(3):
                mx.random.seed(812 + i * 97 + j + n * 10000)
                a = next(
                    model.generate(
                        text=text,
                        ref_audio=str(ref),
                        inference_timesteps=7 + n * 2,
                        cfg_value=2.1,
                        max_tokens=580,
                    )
                )
                x = np.asarray(a.audio).flatten()
                seconds = len(x) / a.sample_rate
                if (
                    0.042 < seconds / len(text) < 0.16
                    and seconds < 45
                    and np.isfinite(x).all()
                    and np.std(x) > 0.002
                ):
                    tmp = dest.with_suffix('.tmp.wav')
                    sf.write(tmp, x, a.sample_rate)
                    tmp.replace(dest)
                    break
            else:
                raise ValueError(f'Geçersiz kayıt {i}/{j}')
            print(i, j, round(seconds, 1), flush=True)
            mx.clear_cache()


if __name__ == '__main__':
    speak(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else 'tr')
