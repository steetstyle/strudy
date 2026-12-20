"""Isolated MLX process. Generate a synthetic speaker, then reuse its timbre."""
import json
import sys
from pathlib import Path


def speak(folder):
    import mlx.core as mx
    import numpy as np
    import soundfile as sf
    from huggingface_hub import snapshot_download
    from mlx_audio.tts.utils import load

    model = load(snapshot_download('mlx-community/VoxCPM2-4bit', local_files_only=True))

    def render(path, text, seed, **options):
        mx.random.seed(seed)
        sample = next(model.generate(text=text, inference_timesteps=14, cfg_value=2.1,
                                     max_tokens=350, **options))
        audio = np.asarray(sample.audio).flatten()
        if not np.isfinite(audio).all() or np.std(audio) < .001:
            raise ValueError('Geçersiz ses')
        sf.write(path, audio, sample.sample_rate)

    ref = folder / 'speaker.wav'
    render(ref, 'Şimdi bir düşün. Bir cümlenin sonuna geldiğinde, başındaki kelimeyi nasıl hatırlıyorsun? '
                'İşin güzel tarafı, bu bağlantıyı görebiliyoruz.', 103,
           instruct='A Turkish man in his early thirties, a warm calm and resonant storyteller, natural Istanbul '
                    'Turkish, interested in the listener, gently curious, soft low voice, clean and clear close '
                    'microphone, unhurried')
    lines = json.loads((folder / 'lines.json').read_text())
    for i, line in enumerate(lines):
        for retry in range(3):
            path = folder / f'{i}.wav'
            render(path, line, 211+i+retry*42, ref_audio=str(ref))
            if .04 < sf.info(path).duration / len(line) < .19:
                break
        else:
            raise ValueError(f'Konuşma süresi beklenen aralığın dışında ({i+1})')
        print(i+1, '/', len(lines), flush=True)


if __name__ == '__main__':
    speak(Path(sys.argv[1]))
