"""Word timings by CTC forced alignment, plus a read-back quality check.

Model: facebook/wav2vec2-large-960h-lv60-self (Apache-2.0), English characters.
The same model's greedy transcription is compared with the expected text (character error
rate), which catches TTS chunks that skipped, repeated or garbled words.
The Viterbi alignment is implemented here (numpy), not taken from torchaudio, whose
forced_align API is deprecated.
"""
from __future__ import annotations

import os

from quality import recognition

import numpy as np
import soundfile as sf
import torch

MODEL_ID = "facebook/wav2vec2-large-960h-lv60-self"
SR = 16000


class Aligner:
    def __init__(self, device: str | None = None, *, local_files_only: bool = False):
        from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
        self.device = device or ("cuda" if os.getenv("STRUDY_CPU") != "1" and torch.cuda.is_available() else "cpu")
        self.proc = Wav2Vec2Processor.from_pretrained(MODEL_ID, local_files_only=local_files_only)
        self.model = Wav2Vec2ForCTC.from_pretrained(MODEL_ID, local_files_only=local_files_only).to(self.device).eval()
        if self.device == "cuda":
            self.model = self.model.half()
        vocab = self.proc.tokenizer.get_vocab()
        self.vocab = vocab
        self.inv = {i: c for c, i in vocab.items()}
        self.blank = vocab[self.proc.tokenizer.pad_token]
        self.sep = vocab["|"]
        # Samples per output frame (conv stack stride).
        self.hop = int(np.prod(self.model.config.conv_stride))

    @staticmethod
    def load_16k(path) -> np.ndarray:
        wav, sr = sf.read(str(path), dtype="float32", always_2d=True)
        wav = wav.mean(axis=1)
        if sr != SR:
            import torchaudio.functional as AF
            wav = AF.resample(torch.from_numpy(wav), sr, SR).numpy()
        return wav

    @torch.inference_mode()
    def logprobs(self, wav: np.ndarray) -> np.ndarray:
        x = self.proc(wav, sampling_rate=SR, return_tensors="pt").input_values.to(self.device)
        if self.device == "cuda":
            x = x.half()
        logits = self.model(x).logits[0].float()
        return torch.log_softmax(logits, dim=-1).cpu().numpy()

    def greedy(self, lp: np.ndarray) -> str:
        ids = lp.argmax(-1)
        out, prev = [], -1
        for i in ids:
            if i != prev and i != self.blank:
                out.append(self.inv[int(i)])
            prev = i
        return "".join(out).replace("|", " ").strip()

    def align(self, wav_path, tokens: list[str]) -> dict:
        """tokens: uppercase words. Returns per-token (start, end) seconds, CER, mean score."""
        wav = self.load_16k(wav_path)
        lp = self.logprobs(wav)
        frame = self.hop / SR
        # Target: W O R D | W O R D ...; characters outside the vocabulary are dropped.
        targets, owner = [], []
        for k, tok in enumerate(tokens):
            if k:
                targets.append(self.sep); owner.append(-1)
            for ch in tok:
                if ch in self.vocab:
                    targets.append(self.vocab[ch]); owner.append(k)
        spans = [(np.nan, np.nan)] * len(tokens)
        expected = " ".join(tokens)
        heard = self.greedy(lp)
        qc = recognition(expected, heard)
        # Repeated adjacent CTC symbols need a blank frame between them.
        if not targets or len(targets) + sum(a == b for a, b in zip(targets, targets[1:])) > lp.shape[0]:
            qc["flags"].append("unaligned")
            return {**qc, "spans": spans, "score": -99.0, "dur": len(wav) / SR}
        path, score = viterbi(lp, np.array(targets), self.blank)
        first: dict[int, int] = {}
        last: dict[int, int] = {}
        for t, j in enumerate(path):     # j: index into targets, or -1 for blank
            if j >= 0 and owner[j] >= 0:
                k = owner[j]
                first.setdefault(k, t)
                last[k] = t
        spans = [((first[k]) * frame, (last[k] + 1) * frame) if k in first else (np.nan, np.nan)
                 for k in range(len(tokens))]
        return {**qc, "spans": spans, "score": round(score, 4),
                "dur": len(wav) / SR}


def viterbi(lp: np.ndarray, targets: np.ndarray, blank: int) -> tuple[list[int], float]:
    """CTC Viterbi forced alignment. Returns, per frame, the target index emitted (-1 = blank)."""
    T = lp.shape[0]
    L = len(targets)
    S = 2 * L + 1
    ext = np.full(S, blank, dtype=np.int64)
    ext[1::2] = targets
    skip_ok = np.zeros(S, dtype=bool)
    skip_ok[3::2] = targets[1:] != targets[:-1]
    NEG = -1e30
    dp = np.full(S, NEG)
    dp[0] = lp[0, ext[0]]
    dp[1] = lp[0, ext[1]]
    back = np.zeros((T, S), dtype=np.int8)
    for t in range(1, T):
        stay = dp
        prev1 = np.concatenate(([NEG], dp[:-1]))
        prev2 = np.where(skip_ok, np.concatenate(([NEG, NEG], dp[:-2])), NEG)
        stack = np.stack([stay, prev1, prev2])
        choice = stack.argmax(0)
        dp = stack[choice, np.arange(S)] + lp[t, ext]
        back[t] = choice
    s = S - 1 if dp[S - 1] >= dp[S - 2] else S - 2
    score = float(max(dp[S - 1], dp[S - 2])) / T
    path = [0] * T
    for t in range(T - 1, -1, -1):
        path[t] = (s - 1) // 2 if s % 2 == 1 else -1
        s -= int(back[t, s])
    return path, score
