"""Render a chapter as a 1080p MP4: the PDF page with the spoken word highlighted.

    python reader/video.py ch01               # normal speed
    python reader/video.py ch01 --speed 1.25  # faster narration, pitch kept (ffmpeg atempo)

Frames are piped raw into ffmpeg (no temporary images on disk). Uses the GPU encoder
(VideoToolbox or NVENC) when available, otherwise libx264.

A video cannot be told what to leave out, so it follows the player's defaults: citations and the
reference list (off there unless asked for) are cut from it, sound and picture alike.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import OUTPUT, ffmpeg, read_json  # noqa: E402

VIDEO_SKIP = {"cite", "ref"}      # asides the player leaves out by default
SR = 44100
W, H = 1920, 1080
FPS = 25
BG = (28, 28, 32)
WORD = (255, 196, 0, 120)
WORD_EDGE = (220, 150, 0, 200)
LINE = (255, 220, 120, 46)
INK = (236, 236, 240)
MUTED = (150, 150, 160)
ACCENT = (251, 146, 60)


def highlight(draw, box, radius, **style):
    """Keep both rounded edges inside the integer bounds of even a tiny glyph."""
    left, top, right, bottom = map(round, box)
    limit = (min(right - left, bottom - top) - 2) // 2
    draw.rounded_rectangle((left, top, right, bottom), radius=max(0, min(radius, limit)), **style)


def font(size: int, bold: bool = False):
    for name in (("segoeuib.ttf" if bold else "segoeui.ttf"), "Arial Bold.ttf" if bold else "Arial.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def has_encoder(encoder) -> bool:
    try:
        r = subprocess.run([ffmpeg(), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=black:s=256x256:d=0.1", "-c:v", encoder, "-f", "null", "-"],
                           capture_output=True, timeout=30)
        return r.returncode == 0
    except Exception:
        return False


class Layout:
    """Page on a 1920x1080 canvas, chapter info in the left margin.

    Books: the whole page fits the frame. Papers (small two-column print): the page is shown at
    reading size (1400 px wide) and the view glides up and down to keep the spoken line in sight."""

    def __init__(self, book: dict, ch_dir: Path):
        self.book, self.dir = book, ch_dir
        pg = book["pages"][0]
        self.zoom = "asides" in book
        if self.zoom:
            self.pw = 1400
            self.ph = round(pg["height"] * self.pw / pg["width"])
            self.px, self.py = W - self.pw - 30, 0
        else:
            self.ph = H - 40
            self.pw = round(pg["width"] * self.ph / pg["height"])
            self.px = (W - self.pw) // 2 + 120
            self.py = 20
        self.f_title = font(34, bold=True)
        self.f_small = font(24)
        self._p, self._panel, self._page = None, None, None

    def _load(self, p: int):
        if p != self._p:                          # keep one page in memory
            pg = self.book["pages"][p]
            self._page = Image.open(self.dir / pg["image"]).convert("RGB").resize((self.pw, self.ph), Image.LANCZOS)
            canvas = Image.new("RGBA", (W, H), BG + (255,))
            d = ImageDraw.Draw(canvas)
            x, y, maxw = 40, 60, self.px - 80
            for line in wrap(self.book["title"], self.f_title, maxw, d):
                d.text((x, y), line, font=self.f_title, fill=INK)
                y += 46
            d.text((x, y + 16), f"Sayfa {p + 1} / {len(self.book['pages'])}  ·  PDF s. {pg['pdf_page']}",
                   font=self.f_small, fill=MUTED)
            self._panel, self._p = canvas, p

    def max_cam(self) -> int:
        return max(self.ph - H, 0) if self.zoom else 0

    def cam_for(self, line_box) -> float:
        """View offset (page pixels) that puts the line a little above the middle of the frame."""
        if not self.zoom or not line_box:
            return 0.0
        mid = (line_box[1] + line_box[3]) / 2 * self.ph
        return min(max(mid - 0.42 * H, 0), self.max_cam())

    def frame(self, p: int, word: dict | None, line_box, progress: float, cam: int = 0) -> bytes:
        self._load(p)
        img = self._panel.copy()
        if self.zoom:
            img.paste(self._page.crop((0, cam, self.pw, cam + H)), (self.px, 0))
        else:
            img.paste(self._page, (self.px, self.py))
        ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        if line_box:
            x0, y0, x1, y1 = self.box(line_box, cam, pad=8)
            highlight(d, (x0, y0, x1, y1), radius=4, fill=LINE)
        if word:
            x0, y0, x1, y1 = self.box((word["x0"], word["y0"], word["x1"], word["y1"]), cam, pad=3)
            highlight(d, (x0, y0, x1, y1), radius=3, fill=WORD, outline=WORD_EDGE, width=2)
        img = Image.alpha_composite(img, ov)
        d = ImageDraw.Draw(img)
        bx0, bx1, by = 40, self.px - 40, H - 60
        d.rounded_rectangle((bx0, by, bx1, by + 8), radius=4, fill=(60, 60, 66))
        d.rounded_rectangle((bx0, by, bx0 + max(8, int((bx1 - bx0) * progress)), by + 8), radius=4, fill=ACCENT)
        return img.convert("RGB").tobytes()

    def box(self, b, cam=0, pad=0):
        x0, y0, x1, y1 = b
        return (self.px + x0 * self.pw - pad, self.py + y0 * self.ph - cam,
                self.px + x1 * self.pw + pad, self.py + y1 * self.ph - cam)


def wrap(text, fnt, maxw, d):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=fnt) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w
    return lines + [cur] if cur else lines


def cuts_of(book: dict) -> list[list[float]]:
    """The time spans the video leaves out, merged and sorted."""
    out: list[list[float]] = []
    for s, e in sorted((a["s"], a["e"]) for a in book.get("asides", []) if a["type"] in VIDEO_SKIP):
        if e <= s:
            continue
        if out and s <= out[-1][1]:
            out[-1][1] = max(out[-1][1], e)
        else:
            out.append([s, e])
    return out


def shift(t: float, cuts: list[list[float]]) -> float | None:
    """Time t of the full narration in the cut one; None inside a cut."""
    d = 0.0
    for s, e in cuts:
        if t >= e:
            d += e - s
        elif t >= s:
            return None
        else:
            break
    return t - d


def cut_audio(src: Path, cuts: list[list[float]], dst: Path) -> None:
    """Write the narration without the cut spans (sample-exact) as a WAV file."""
    import numpy as np
    import soundfile as sf
    raw = subprocess.run([ffmpeg(), "-loglevel", "error", "-i", str(src), "-f", "s16le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    pcm = np.frombuffer(raw, np.int16)
    keep, t0 = [], 0
    for s, e in cuts:
        keep.append(pcm[t0:int(round(s * SR))])
        t0 = int(round(e * SR))
    keep.append(pcm[t0:])
    sf.write(str(dst), np.concatenate(keep), SR, subtype="PCM_16")


def render(ch_id: str, speed: float = 1.0, seconds: float | None = None, out: Path | None = None) -> Path:
    ch_dir = OUTPUT / ch_id
    book = read_json(ch_dir / "book.json")
    lay = Layout(book, ch_dir)
    cuts = cuts_of(book)
    events = []                                   # (time, page, word, line_box, end) in output time
    for p, pg in enumerate(book["pages"]):
        lines = {}
        for w in pg["words"]:
            b = lines.setdefault(w["line"], [1, 1, 0, 0])
            b[0] = min(b[0], w["x0"]); b[1] = min(b[1], w["y0"])
            b[2] = max(b[2], w["x1"]); b[3] = max(b[3], w["y1"])
        for w in pg["words"]:
            s = shift(w["s"], cuts)
            if s is None:                         # a word that is cut out
                continue
            e = shift(w["e"], cuts)
            e = s if e is None else e
            events.append((s / speed, p, w, lines[w["line"]], e / speed))
    events.sort(key=lambda e: e[0])
    duration = shift(book["duration"], cuts)
    duration = (book["duration"] - sum(e - s for s, e in cuts) if duration is None else duration) / speed
    n_frames = int(min(duration, seconds or duration) * FPS) + 1
    audio_in = ch_dir / book["audio"]
    if cuts:
        audio_in = ch_dir / "_video_audio.wav"
        cut_audio(ch_dir / book["audio"], cuts, audio_in)

    suffix = "" if speed == 1 else f"_{speed:g}x"
    out = out or ch_dir / f"{ch_id}{suffix}.mp4"
    afilter = [] if speed == 1 else ["-filter:a", atempo_chain(speed)]
    venc = ["-c:v", "libx264", "-preset", "medium", "-crf", "20"]
    if os.getenv("STRUDY_CPU") != "1":
        if sys.platform == "darwin" and has_encoder("h264_videotoolbox"):
            venc = ["-c:v", "h264_videotoolbox", "-b:v", "10M"]
        elif has_encoder("h264_nvenc"):
            venc = ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "23"]
    cmd = [ffmpeg(), "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", str(audio_in), *afilter,
           *venc, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k",
           "-shortest", "-movflags", "+faststart", str(out)]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ei, cur_key, cur_bytes = -1, None, None
    first_page = events[0][1] if events else 0
    cam, cam_page = 0.0, None                     # view offset, eased toward the spoken line
    for f in range(n_frames):
        t = f / FPS
        while ei + 1 < len(events) and events[ei + 1][0] <= t:
            ei += 1
        if ei >= 0:
            _, p, w, lb, w_end = events[ei]
            # Highlight only while the word is (about to be) spoken; pauses keep the line band.
            active = w if t <= w_end + 0.25 else None
        else:
            p, w, lb, active = first_page, None, None, None
        target = lay.cam_for(lb) if lb else cam
        cam = target if p != cam_page else cam + (target - cam) * 0.16
        if abs(target - cam) < 1:
            cam = target
        cam_page = p
        key = (p, id(active) if active else None, id(lb) if lb else None, int(f / FPS), int(cam))
        if key != cur_key:
            cur_bytes = lay.frame(p, active, lb, t / duration if duration else 0, int(cam))
            cur_key = key
        proc.stdin.write(cur_bytes)
        if f % (FPS * 60) == 0:
            print(f"  video {ch_id}: {t / 60:.0f}/{duration / 60:.0f} dk", flush=True)
    proc.stdin.close()
    code = proc.wait()
    if cuts:
        audio_in.unlink(missing_ok=True)
    if code != 0:
        raise SystemExit("ffmpeg video üretimi başarısız")
    print(f"  ✓ {out}")
    return out


def atempo_chain(speed: float) -> str:
    parts, s = [], speed
    while s > 2.0:
        parts.append("atempo=2.0"); s /= 2.0
    while s < 0.5:
        parts.append("atempo=0.5"); s /= 0.5
    parts.append(f"atempo={s:.4f}")
    return ",".join(parts)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("chapters", nargs="+")
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    for c in a.chapters:
        render(c, a.speed)
