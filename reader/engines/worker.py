"""TTS worker, run inside an engine's own venv (each engine pins different torch/transformers).

    <engine-venv>/python.exe reader/engines/worker.py jobs.json

jobs.json: {"engine": "ming"|"voxcpm"|"kokoro", "voice": "...", "seed": 1234,
            "items": [{"text": "...", "out": "C:/.../chunk.wav"}, ...]}
Existing outputs are skipped, so an interrupted run resumes where it stopped.
Prints one JSON line per finished item: {"done": out, "sec": audio_seconds, "rtf": ...}.
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import numpy as np
import soundfile as sf

HOME = Path(os.environ.get("STRUDY_HOME", Path.home() / ".strudy"))


def seed_all(seed: int):
    import random
    import torch
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)


# ------------------------------------------------------------------ Ming-3.0-tts 0.5B (MIT)
class Ming:
    def __init__(self, voice: str):
        sys.path.insert(0, str(HOME / "ming-repo"))
        from ming_tts import MingTTS
        self.m = MingTTS("inclusionAI/Ming-3.0-tts-0.5b", text_normalization=False)
        self.sr = self.m.sample_rate
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import ming_fast                      # flow head as a CUDA graph: same output, ~2.5x faster
        ming_fast.patch(self.m)
        self.voice = voice or "UK_George"

    def __call__(self, text: str) -> np.ndarray:
        wav = self.m.synthesize(task="IP", text=text, controls={"ip": self.voice},
                                use_zero_spk_emb=True)
        return wav.float().cpu().numpy().reshape(-1)


# ------------------------------------------------------------------ VoxCPM2 (Apache-2.0)
VOX_VOICES = {
    "narrator_m": "A calm, warm middle-aged male narrator with a clear American accent, "
                  "measured pace, audiobook style",
    "narrator_f": "A calm, warm female narrator in her thirties with a clear American accent, "
                  "measured pace, audiobook style",
    "uk_f": "A warm, articulate British woman in her forties with received pronunciation, "
            "natural flowing conversational delivery, engaging audiobook narration",
    "uk_m": "A deep, warm British man in his fifties, thoughtful and engaging, "
            "natural flowing audiobook narration with gentle expressiveness",
    "us_f_bright": "A bright, clear young American woman, lively and friendly, "
                   "natural storytelling with varied intonation",
    "us_m_friendly": "A friendly young American man with a relaxed, conversational podcast tone, "
                     "natural rhythm and clear diction",
    "professor": "An older American male professor giving a relaxed, engaging lecture, "
                 "warm, wise and slightly playful, clear diction",
    "us_f_low": "A woman in her forties with a low, smooth, calm American voice, "
                "intimate and reassuring documentary narration",
    # Written for Thinking, Fast and Slow: intelligent popular-science non-fiction told in a
    # personal, curious, gently witty first-person voice. Each varies age, sex, accent and timbre.
    "tf01_mentor": "A thoughtful American man in his sixties, warm and wise, explaining the psychology "
                   "of the mind like a beloved mentor, unhurried, gently humorous, natural conversational rhythm",
    "tf02_scholar": "An intelligent American woman in her forties, clear and confident, explaining scientific "
                    "ideas with curiosity and warmth, natural varied intonation",
    "tf03_oxford": "A British man in his fifties with a rich, resonant voice, an Oxford lecturer telling "
                   "engaging stories about the human mind, crisp diction, dry wit",
    "tf04_documentary": "A British woman in her thirties, a science documentary presenter, bright, articulate "
                        "and engaging, flowing natural delivery",
    "tf05_baritone": "A calm American man in his forties with a smooth baritone, measured and reassuring, "
                     "premium non-fiction audiobook narration",
    "tf06_friend": "A warm American woman in her fifties, gentle and thoughtful, like reading an insightful "
                   "book aloud to a friend, relaxed natural pacing",
    "tf07_curious": "A curious, enthusiastic American man in his thirties, explaining surprising research "
                    "findings with genuine interest, lively but clear",
    "tf08_bbc": "A mature British woman in her sixties, elegant and composed, intelligent and slightly wry, "
                "classic radio narration",
    "tf09_storyteller": "An American male storyteller in his fifties with a slightly gravelly voice, "
                        "conversational and intimate, drawing the listener into each anecdote",
    "tf10_podcast": "A young American woman in her late twenties, crisp and articulate, a modern science "
                    "podcast host, friendly and natural",
    "tf11_analyst": "A Canadian man in his forties with a neutral North American accent, clear, even-tempered "
                    "and analytical, natural audiobook narration",
    "tf12_irish": "An Irish woman in her forties with a soft, lilting accent, warm, thoughtful and engaging, "
                  "natural storytelling",
    "tf13_scottish": "A Scottish man in his fifties with a gentle accent, calm, wise and good-humoured, "
                     "thoughtful narration",
    "tf14_alto": "An American woman in her forties with a deep, rich alto voice, poised and authoritative, "
                 "serious non-fiction narration",
    "tf15_teacher": "A young British man in his thirties, clear and friendly, explaining ideas simply and "
                    "naturally like a good teacher",
    "tf16_elder": "An elderly American man in his seventies, kind and reflective, sharing a lifetime of "
                  "insight with quiet humor, slow and clear",
    # Blends of tf02_scholar + tf07_curious + tf10_podcast written as one description.
    "mix01_desc": "An intelligent, curious American woman in her early thirties, a science podcast host: "
                  "clear and confident, crisp and articulate, explaining surprising research findings with "
                  "genuine enthusiasm and warmth, natural varied intonation, friendly conversational rhythm",
    "mix02_desc": "A bright, articulate young American woman, part scholar and part podcast host, lively "
                  "curiosity balanced with calm confidence, warm and engaging, natural flowing delivery",
    "mix03_desc": "A confident American woman in her late thirties with a clear, warm voice, explains ideas "
                  "about the mind with infectious curiosity, crisp diction, relaxed and friendly, "
                  "natural audiobook narration",
    "mix04_desc": "An enthusiastic, curious young American woman with a bright, slightly higher voice, a "
                  "science podcast host who is also a sharp scholar, lively and expressive yet clear and "
                  "articulate, natural conversational rhythm",
    "mix05_desc": "A lively American woman in her early thirties, quick-witted and genuinely fascinated by "
                  "how the mind works, crisp and confident, warm and animated storytelling",
}
# Blends of designed voices: (reference voices -> timbre, prompt voice -> rhythm and delivery).
# Several reference voices are joined into one reference clip.
VOX_MIX = {
    "mix_s_c": (["tf02_scholar"], "tf07_curious"),
    "mix_s_p": (["tf02_scholar"], "tf10_podcast"),
    "mix_c_s": (["tf07_curious"], "tf02_scholar"),
    "mix_c_p": (["tf07_curious"], "tf10_podcast"),
    "mix_p_s": (["tf10_podcast"], "tf02_scholar"),
    "mix_p_c": (["tf10_podcast"], "tf07_curious"),
    "mix_trio_s": (["tf02_scholar", "tf07_curious", "tf10_podcast"], "tf02_scholar"),
    "mix_trio_p": (["tf02_scholar", "tf07_curious", "tf10_podcast"], "tf10_podcast"),
    # prompt None = reference-only mode: timbre comes from the joined reference clip alone.
    "mix_trio_ref": (["tf02_scholar", "tf07_curious", "tf10_podcast"], None),
    "mix_sc_ref": (["tf02_scholar", "tf07_curious"], None),
}
VOX_REF_TEXT = ("This book presents my current understanding of judgment and decision making, "
                "which has been shaped by psychological discoveries of recent decades.")


class VoxCPM2:
    """Voice design once, then clone that reference for every chunk so the voice stays constant."""

    def __init__(self, voice: str):
        from voxcpm import VoxCPM
        cpu = os.environ.get("STRUDY_CPU") == "1"
        self.m = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False,
                                        device="cpu" if cpu else None, optimize=not cpu)
        if cpu:
            # Cast only after the checkpoint has been released. Emulated bfloat16
            # is slow on consumer CPUs. KV caches are outside Module.float().
            import torch
            model = self.m.tts_model.float()
            model.config.dtype = "float32"
            for lm in (model.base_lm, model.residual_lm):
                lm.setup_cache(1, model.config.max_length, "cpu", torch.float32)
        self.sr = self.m.tts_model.sample_rate
        self.set_voice(voice or "narrator_m")

    def _designed(self, voice: str) -> Path:
        """Designs the voice from its description on first use (seeded, so it is reproducible)."""
        ref = HOME / "voices" / f"voxcpm_{voice}.wav"
        if not ref.exists():
            ref.parent.mkdir(parents=True, exist_ok=True)
            desc = VOX_VOICES.get(voice, voice)
            seed_all(1234)
            wav = self.m.generate(text=f"({desc}){VOX_REF_TEXT}", cfg_value=2.0, inference_timesteps=10)
            sf.write(ref, wav, self.sr)
        return ref

    def set_voice(self, voice: str):
        """Reference audio gives the timbre, the prompt audio (which reads VOX_REF_TEXT) the delivery."""
        if voice in VOX_MIX:
            refs, prompt = VOX_MIX[voice]
            paths = [self._designed(v) for v in refs]
            if len(paths) == 1:
                ref = paths[0]
            else:
                ref = HOME / "voices" / f"voxcpm_{voice}_ref.wav"
                if not ref.exists():
                    gap = np.zeros(int(0.4 * self.sr), np.float32)
                    parts = [sf.read(str(p), dtype="float32")[0] for p in paths]
                    sf.write(ref, np.concatenate([x for p in parts for x in (p, gap)]), self.sr)
            self.ref, self.prompt = str(ref), str(self._designed(prompt)) if prompt else None
        else:
            self.ref = self.prompt = str(self._designed(voice))

    def __call__(self, text: str) -> np.ndarray:
        prompt = dict(prompt_wav_path=self.prompt, prompt_text=VOX_REF_TEXT) if self.prompt else {}
        return np.asarray(self.m.generate(
            text=text, reference_wav_path=self.ref, cfg_value=2.0, inference_timesteps=10, **prompt,
        ), dtype=np.float32).reshape(-1)


# ------------------------------------------------------------------ Kokoro-82M (Apache-2.0)
class Kokoro:
    def __init__(self, voice: str):
        from kokoro import KPipeline
        self.voice = voice or "am_michael"
        self.speed = 1.0
        self.p = KPipeline(lang_code="b" if self.voice.startswith("b") else "a", repo_id="hexgrad/Kokoro-82M")
        self.sr = 24000

    def __call__(self, text: str) -> np.ndarray:
        parts = [np.asarray(a, dtype=np.float32) for _, _, a in self.p(text, voice=self.voice, speed=self.speed)]
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)


ENGINES = {"ming": Ming, "voxcpm": VoxCPM2, "kokoro": Kokoro}


def run_at_full_speed() -> None:
    """Opt this process out of Windows power throttling (EcoQoS). A windowless background process can
    be moved to efficiency cores at a low clock; autoregressive TTS is bound by the one Python thread
    that feeds the GPU, so it slowed from RTF 0.75 to 5 and the GPU, starved, clocked itself down.
    Only affects this process."""
    if sys.platform != "win32":
        return
    import ctypes
    from ctypes import wintypes

    class PowerThrottling(ctypes.Structure):
        _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetProcessInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    k32.SetProcessInformation.restype = wintypes.BOOL
    k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.SetPriorityClass.restype = wintypes.BOOL
    me = k32.GetCurrentProcess()
    state = PowerThrottling(1, 0x1 | 0x4, 0)   # EXECUTION_SPEED | IGNORE_TIMER_RESOLUTION: not throttled
    k32.SetProcessInformation(me, 4, ctypes.byref(state), ctypes.sizeof(state))  # ProcessPowerThrottling
    k32.SetPriorityClass(me, 0x8000)                                             # ABOVE_NORMAL


def main(jobs_path: str):
    if os.environ.get("STRUDY_CPU") != "1":
        run_at_full_speed()
    jobs = json.loads(Path(jobs_path).read_text(encoding="utf-8"))
    todo = [it for it in jobs["items"] if not Path(it["out"]).exists()]
    if not todo:
        return
    engine = ENGINES[jobs["engine"]](jobs.get("voice"))
    if jobs["engine"] == "kokoro":
        engine.speed = float(jobs.get("speed", 1.0))
    for it in todo:
        if jobs.get("reserve_gpu_mb"):
            import torch
            if torch.cuda.is_available() and torch.cuda.mem_get_info()[0] < jobs["reserve_gpu_mb"] * 1024**2:
                print("Mevcut GPU işi için bellek ayrıldı.", flush=True)
                return
        if Path(it["out"]).is_file():
            continue
        seed_all(int(jobs.get("seed", 1234)))
        t0 = time.time()
        wav = engine(it["text"])
        out = Path(it["out"])
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp = out.with_suffix(f".{os.getpid()}.tmp.wav")
        sf.write(tmp, wav, engine.sr, subtype="PCM_16")
        os.replace(tmp, out)
        sec = len(wav) / engine.sr
        print(json.dumps({"done": str(out), "sec": round(sec, 2),
                          "rtf": round((time.time() - t0) / max(sec, 1e-3), 3)}), flush=True)


if __name__ == "__main__":
    from contextlib import nullcontext
    from gpu_queue import gpu_slot
    # VoxCPM2 needs most of the GPU. Let an active batch finish before loading it.
    jobs = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    exclusive = jobs["engine"] in ("voxcpm", "ming") and os.environ.get("STRUDY_CPU") != "1"
    with (gpu_slot() if exclusive else nullcontext()):
        main(sys.argv[1])
