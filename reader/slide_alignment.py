"""Turkish slide narration: align the exact TTS transcript to the original WAV."""

import hashlib
import re
from functools import lru_cache

from common import read_json, write_json
from illustrated_paragraphs import pronunciation

MODEL = "ceyda/wav2vec2-base-760-turkish"
REVISION = "b16ea5119c4b46aa9e8f79ca57e3d6aa3a204d0a"
VERSION = "tr-ctc-2"
SYMBOLS = str.maketrans(
    {
        "α": "alfa",
        "β": "beta",
        "γ": "gama",
        "μ": "mü",
        "σ": "sigma",
        "θ": "teta",
        "Δ": "delta",
        "τ": "tau",
        "×": "çarpı",
        "I": "ı",
        "İ": "i",
    }
)


def model_path(offline=True):
    from huggingface_hub import snapshot_download

    return snapshot_download(
        MODEL,
        revision=REVISION,
        allow_patterns=["*.json", "model.safetensors"],
        local_files_only=offline,
    )


@lru_cache(maxsize=1)
def engine():
    from align import Aligner

    model = Aligner(local_files_only=True, model_id=model_path())
    # In this checkpoint silence is emitted as ID 0 (<s>), not tokenizer pad ID 1.
    model.blank = model.vocab["<s>"]
    return model


def tokens(text):
    for index, m in enumerate(re.finditer(r"\S+", text)):
        normalized = pronunciation(m[0]).translate(SYMBOLS).lower()
        parts = re.findall(
            "[a-zçğıöşüâî]+", normalized.replace("'", "").replace("’", "")
        )
        if parts:
            yield index, m.start(), parts


def decode(audio, text, model):
    from align import viterbi, SR
    import numpy as np

    lp = model.logprobs(audio)
    ids = []
    owners = []
    offsets = {}
    for index, start, parts in tokens(text):
        offsets[index] = start
        for part in parts:
            if ids:
                ids.append(model.sep)
                owners.append(-1)
            for ch in part:
                ids.append(model.vocab[ch])
                owners.append(index)
    if not ids or len(ids) + sum(a == b for a, b in zip(ids, ids[1:])) > len(lp):
        raise ValueError("Ses ve metin hizalanamadı")
    path, score = viterbi(lp, np.asarray(ids), model.blank)
    spans = {}
    for i, j in enumerate(path):
        if j >= 0 and owners[j] >= 0:
            k = owners[j]
            spans.setdefault(k, [i, i])[1] = i
    if len(spans) != len(offsets):
        raise ValueError("Eksik kelime hizalaması")
    hop = model.hop / SR
    words = [
        dict(
            index=k,
            offset=offsets[k],
            start=round(a * hop, 4),
            end=round((b + 1) * hop, 4),
        )
        for k, (a, b) in spans.items()
    ]
    return dict(words=words, score=round(float(score), 4), frame=hop)


def align_pcm(folder, pcm, rate, text):
    import numpy as np
    from scipy.signal import resample_poly

    fingerprint = hashlib.sha256((VERSION + REVISION + str(rate) + text).encode())
    fingerprint.update(pcm)
    cache = folder / "word-times" / (fingerprint.hexdigest() + ".json")
    if cache.exists():
        return read_json(cache)
    audio = np.frombuffer(pcm, dtype="<i2").astype("float32") / 32768
    result = decode(resample_poly(audio, 16000, rate), text, engine())
    write_json(cache, result)
    return result
