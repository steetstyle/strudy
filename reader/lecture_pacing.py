"""Keep natural phrase contours, normalizing only paragraph-level drift."""

import re
import subprocess
import numpy as np
from common import ffmpeg


def pitch(x, rate):
    # Normalized short-time autocorrelation. Ignore weak/unvoiced windows.
    stride = max(1, rate // 4000)
    y = x[::stride]
    hz = rate / stride
    size = round(0.05 * hz)
    if len(y) < size:
        return 0.0
    frames = np.lib.stride_tricks.sliding_window_view(y, size)[:: size // 2]
    frames = frames[np.std(frames, axis=1) > 0.4 * np.std(x)].astype(float)
    if not len(frames):
        return 0.0
    frames -= frames.mean(axis=1, keepdims=True)
    power = abs(np.fft.rfft(frames, 2 * size)) ** 2
    corr = np.fft.irfft(power)[:, : round(hz / 110)]
    corr /= np.maximum(corr[:, :1], 1e-10)
    peaks = (corr[:, 1:-1] > corr[:, :-2]) & (corr[:, 1:-1] >= corr[:, 2:]) & (corr[:, 1:-1] > 0.47)
    peaks[:, : int(hz / 355) - 1] = False
    voiced = peaks.any(axis=1)
    if voiced.sum() < 6:
        return 0.0
    lag = 1 + peaks[voiced].argmax(axis=1)
    row = np.flatnonzero(voiced)
    left, middle, right = (corr[row, lag + k] for k in (-1, 0, 1))
    offset = 0.5 * (right - left) / (2 * middle - left - right)
    return float(np.median(hz / (lag + offset)))


def pauses(x, rate):
    hop = round(rate * 0.01)
    frames = x[: len(x) // hop * hop].reshape(-1, hop)
    quiet = np.mean(frames**2, axis=1) < (0.14 * np.std(x)) ** 2
    edges = np.flatnonzero(np.diff(np.r_[False, quiet, False]))
    return [(a * hop, b * hop) for a, b in edges.reshape(-1, 2) if a and b < len(quiet) and b - a >= 10]


def syllables(text):
    return len(re.findall('[aeıioöuüâîû]', text, re.I))


def soften_tones(x, rate):
    """Attenuate quiet narrow-band ringing. Keep broadband breaths and loud voiced frames."""
    hop = round(rate * 0.02)
    frames = x[: len(x) // hop * hop].reshape(-1, hop)
    if len(frames) < 3:
        return x
    power = abs(np.fft.rfft(frames * np.hanning(hop))) ** 2
    band = power[:, 12:21].sum(axis=1)
    narrow = band / np.maximum(power.sum(axis=1), 1.0e-12)
    quiet = 1 - np.clip((np.std(frames, axis=1) / max(np.std(x), 1.0e-7) - 0.08) / 0.13, 0, 1)
    gain = 1 - 0.97 * quiet * np.clip((narrow - 0.28) / 0.47, 0, 1)
    envelope = np.interp(np.arange(len(x)), (np.arange(len(frames)) + 0.5) * hop, gain)
    return (x * envelope).astype('float32')


def pace(x, rate, text, narrator='v0'):
    target = 235 if narrator == 'v0' else 210
    if narrator == 'v2':
        x = soften_tones(x, rate)
    f0 = pitch(x, rate)
    speed = syllables(text) * rate / len(x)
    tempo = float(np.clip(4.85 / max(speed, 0.1), 0.82, 1.0)) if len(text) > 25 else 0.93
    # One constant sample-rate conversion per take preserves the waveform.
    # Avoid phase artifacts from overlapping time-stretched Turkish vowels.
    tune = (target / f0) ** 0.45 if f0 else 1.0
    shift = float(np.clip(tune * tempo**0.45, 0.89, 1.0))
    filters = f'asetrate={round(rate * shift)},aresample={rate}'
    cmd = [
        ffmpeg(),
        '-loglevel',
        'error',
        '-f',
        'f32le',
        '-ar',
        str(rate),
        '-ac',
        '1',
        '-i',
        '-',
        '-af',
        filters,
        '-f',
        'f32le',
        '-',
    ]
    y = np.frombuffer(subprocess.check_output(cmd, input=x.astype('<f4').tobytes()), dtype='<f4')
    # Only edit quiet regions. Match punctuation to nearby long pauses, never insert
    # silence at an estimated character position inside voiced audio.
    breaks = [(m.end() / len(text), m[0][0]) for m in re.finditer(r'[.?!]\s+', text)]
    cursor = 0
    parts = []
    for a, b in pauses(y, rate):
        seconds = (b - a) / rate
        if seconds < 0.2:
            continue
        at = (a + b) / (2 * len(y))
        dist, mark = min(((abs(t - at), c) for t, c in breaks), default=(1, ''))
        minimum = (0.51 if mark == '?' else 0.4) if dist < 0.065 else 0.24
        change = round((np.clip(seconds, minimum, 0.59) - seconds) * rate)
        # Never gate an existing breath. Change length only in the quietest
        # 10 ms window, leaving the surrounding consonants intact.
        if not change:
            continue
        mid = (a + b) // 2
        if change>0:
            width=round(.01*rate)
            region=y[a+width:b-width]
            energy=np.sum(region[:len(region)//width*width].reshape(-1,width)**2,axis=1)
            mid=a+width+int(energy.argmin())*width+width//2
        start = mid + min(change, 0) // 2
        end = start - min(change, 0)
        fade = min(round(0.005 * rate), start - a, b - end)
        ramp = np.linspace(0, 1, fade, dtype='float32')
        parts.extend(
            [
                y[cursor : start - fade],
                y[start - fade : start] * ramp[::-1],
                np.zeros(max(0, change), 'float32'),
                y[end : end + fade] * ramp,
            ]
        )
        cursor = end + fade
    return np.concatenate(parts + [y[cursor:]])


def align_reveals(markers, samples, rate):
    """Prefer the end of a nearby breath over a cut in the middle of a word."""
    breaks = [b / len(samples) for a, b in pauses(samples, rate) if (b - a) / rate >= 0.24]
    out = [0.0]
    for i, t in enumerate(markers[1:-1], 1):
        near = min(breaks, key=lambda v: abs(v - t), default=t)
        out.append(
            float(
                near
                if abs(near - t) * len(samples) / rate < 0.68
                and out[-1] + 0.12 < near < markers[i + 1] - 0.12
                else t
            )
        )
    return out + [1.0]
