"""MLX paragraph narration with resumable clips and one consistent synthetic speaker."""

from pathlib import Path
import hashlib
import json
import re
import sys
import time

VOICE = 'Young adult female Turkish podcast host with a clear, warm, melodious voice. Friendly, thoughtful and engaging, quiet confidence. Natural Istanbul Turkish. Slow measured pace, precise consonants.'
SAMPLE = 'Bir cümleyi okurken kelimelerin birbirine nasıl bağlandığını hiç düşündün mü? Gel, birlikte küçük bir örneğe bakalım.'


VOICES = {
    'v0': (
        'A native Turkish woman, warm and clear Istanbul Turkish. An experienced female science teacher in her thirties, patient and curious. Gentle mid register. Speaks slowly to one beginner with subtle emphasis and natural breathing. Clean studio voice.',
        132,
    ),
    'v2': (VOICE, 81),
}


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


def pronunciation(text, language='tr'):
    """Phonetic hints for the Turkish voice only. Keep written names on screen."""
    if language != 'tr':
        return text
    text = re.sub(r'["“]?␣m["”]?', "başında boşluk olan me", text)
    text = text.replace('␣', 'boşluk')
    for symbol, spoken in {
        'RMSNorm':'re me se norm', 'RoPE':'rop', 'SiLU':'silu', 'DeltaNet':'delta net',
        'MoE':'uzmanlar karışımı', 'WQ':'çift ve ku', 'WK':'çift ve ke', 'WV':'çift ve ve',
        'Wx':'çift ve iks', 'qᵢ':'ku i', 'kⱼ':'ke je', 'dₖ':'de ke', 'Mᵢⱼ':'me i je',
    }.items():
        text = re.sub(r'\b'+symbol+r'\b', spoken, text)
    sounds = dict(m='me', g='ge', h='he', v='ve', q='ku', k='ke', b='be', z='ze', j='je', x='iks', w='çift ve')
    text = re.sub(r'\b[mghvqkbzjxw]\b', lambda m: sounds[m[0]], text)
    text = re.sub(r"\bDecider[’']de\b", "Disaydır'da", text)
    text = re.sub(r'\bDecider\b', 'Disaydır', text)
    return re.sub(r'\bQwen\b', 'Kuen', text)


def take_settings(text,language,narrator):
    # Very short Turkish prompts need more diffusion steps to avoid repeated onsets.
    if language == 'tr' and narrator == 'v0' and len(text)<25:
        return (6123 if len(text)<20 else 1245),14
    return 812,10


def clip(work, text, narrator='v0', language='tr'):
    seed,steps=take_settings(text,language,narrator)
    text = pronunciation(text, language)
    profile, _ = VOICES[narrator]
    if seed!=812:
        profile += f"/{seed}/{steps}"
    return work / (hashlib.sha256((profile + SAMPLE + text).encode()).hexdigest() + '.wav')


def speak(work, language='tr', narrator='v0'):
    import mlx.core as mx
    import numpy as np
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load

    model = load(snapshot_download('mlx-community/VoxCPM2-4bit', local_files_only=True))
    ref = work / 'narrator.wav'
    profile, seed = VOICES[narrator]
    mx.random.seed(seed if language == 'tr' else 103)
    if language == 'tr':
        sample = SAMPLE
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
            dest = clip(work, text, narrator, language)
            if dest.exists():
                continue
            for n in range(3):
                take,steps=take_settings(text,language,narrator)
                mx.random.seed(take + n * 10000)
                a = next(
                    model.generate(
                        text=pronunciation(text, language),
                        ref_audio=str(ref),
                        inference_timesteps=steps + n * 2,
                        cfg_value=2.1,
                        max_tokens=840,
                    )
                )
                x = np.asarray(a.audio).flatten()
                seconds = len(x) / a.sample_rate
                if (
                    0.042 < seconds / len(text) < 0.16
                    and seconds < 45
                    and np.isfinite(x).all()
                    and 0.002 < np.std(x) < 0.16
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
    speak(
        Path(sys.argv[1]),
        sys.argv[2] if len(sys.argv) > 2 else 'tr',
        sys.argv[3] if len(sys.argv) > 3 else 'v0',
    )
