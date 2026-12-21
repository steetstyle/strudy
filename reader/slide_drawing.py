"""Render declarative teaching diagrams. Never execute model-generated code."""

import math
import re
from functools import lru_cache
from PIL import Image, ImageDraw
from studio_art import font


@lru_cache(maxsize=90)
def face(px):
    return font(px)


def frame(width, page, value, progress, dark):
    scene = value["scene"]
    if "motion" in scene:
        from motion_canvas import draw_motion

        a, b = value["interval"]
        return draw_motion(width, page, scene["motion"], a + (b - a) * progress, dark)
    active = value.get("active", scene["hit"][value["step"]])
    scale = width / 1280

    def px(x):
        return round(scale * x)

    def points(*args):
        return tuple(map(px, args))

    paper, ink, blue, pale, soft, accent = (
        ("#0c1932", "#f6f8ff", "#89bcff", "#2a4061", "#152948", "#ffb964")
        if dark
        else ("#faf9f6", "#102442", "#145dbe", "#ccd9e8", "#e8f0fa", "#d35b15")
    )
    im = Image.new("RGB", (width, px(720)), paper)
    d = ImageDraw.Draw(im)

    def line(coords, c=ink, w=3):
        d.line(points(*coords), fill=c, width=px(w), joint="curve")

    def disk(x, y, r, c, outline=None, w=2):
        d.ellipse(
            points(x - r, y - r, x + r, y + r), fill=c, outline=outline, width=px(w)
        )

    def rect(x, y, w, h, c, r=6, edge=None):
        d.rounded_rectangle(
            points(x, y, x + w, y + h), px(r), fill=c, outline=edge, width=px(3)
        )

    def text(x, y, s, size, color, maxw, anchor="mm"):
        for n in range(size, 10, -1):
            f = face(px(n))
            if d.textlength(s, font=f) <= px(maxw):
                break
        d.text(points(x, y), s, anchor=anchor, font=f, fill=color)

    def arrow(a, b, c, e, color):
        line([a, b, c, e], color, 4)
        t = math.atan2(e - b, c - a)
        for angle in (t - 0.58, t + 0.58):
            line([c, e, c - 14 * math.cos(angle), e - 14 * math.sin(angle)], color, 4)

    text(72, 60, "STRUDY     /     GÖRSEL ANLATIM", 18, blue, 500, "lm")
    text(1208, 60, f"{page:02d}", 20, blue, 80, "rm")
    line([72, 92, 1208, 92], pale, 2)
    text(640, 162, scene["title"], 48, ink, 1120)
    kind = scene["kind"]
    centers = [(240, 382), (640, 382), (1040, 382)]
    if kind == "split":
        centers = [(300, 404), (916, 300), (916, 526)]
    if kind == "merge":
        centers = [(364, 300), (364, 526), (980, 404)]
    phase = min(1, progress * 1.4)
    for a, b in {
        "flow": [(0, 1), (1, 2)],
        "compare": [],
        "merge": [(0, 2), (1, 2)],
        "split": [(0, 1), (0, 2)],
    }[kind]:
        x, y = centers[a]
        u, v = centers[b]
        start = x + 116
        end = u - 116
        arrow(start, y, end, v, blue)
        f = min(1, max(0, phase * 2 - a)) if kind == "flow" else phase
        disk(start + (end - start) * f, y + (v - y) * f, 7, accent)
    for i, (x, y) in enumerate(centers):
        node = scene["abc"[i]]
        label = node["label"]
        c = accent if i == active else blue
        radius = 77 if kind in ("split", "merge") else 101
        disk(x, y, radius, soft, c if i == active else pale, 3)
        t = progress if i == active else 0.65
        icon = node["icon"]
        # Prefer unambiguous visual nouns when a planner supplied a generic glyph.
        for key, pattern in [
            ("ball", r"\btop\b|düşüş|bırakıl|yükseklik|ivme|ilk hız"),
            ("energy", r"enerji"),
            ("clock", r"süre|zaman|bekleme"),
            ("layers", r"katman"),
            ("check", r"doğru sayı|tamamlan"),
            ("matrix", r"tablo|matris|bellek"),
            ("scale", r"ölçek|uzunluk"),
            ("tokens", r"simge|parça|token"),
            ("model", r"ağı\b|model"),
            ("sum", r"toplam|birleştir"),
            ("loop", r"tekrar|yeniden"),
            ("gate", r"kapı|kapalı|maske"),
            ("text", r"metin|soru"),
            ("vector", r"vektör|sayı listesi"),
        ]:
            if re.search(pattern, label, re.I):
                icon = key
                break
        t = min(1, t * 1.4)
        if active == i:
            d.arc(
                points(x - radius - 7, y - radius - 7, x + radius + 7, y + radius + 7),
                -90,
                -90 + int(360 * progress),
                fill=c,
                width=px(4),
            )
        if node.get("symbol"):
            text(x, y, node["symbol"], 74, c, 123)
        elif icon == "ball":
            fall = (
                0
                if re.search("tutul|ilk hız", label, re.I)
                else (t * t if i == active else i / 2)
            )
            for j in range(5):
                disk(x, y - 45 + 86 * (j / 4) ** 2, 3, pale)
            line([x - 43, y + 54, x + 43, y + 54], ink, 3)
            disk(x, y - 45 + 81 * fall, 13, c)
            disk(x - 4, y - 49 + 81 * fall, 3, paper)
        elif icon == "model":
            for sign in (-1, 1):
                for j in (-1, 0, 1):
                    for k in (-1, 1):
                        line([x + sign * 48, y + k * 25, x, y + j * 40], pale, 3)
            for dx in (-48, 0, 48):
                for dy in (-25, 25) if dx else (-40, 0, 40):
                    disk(x + dx, y + dy, 9, c if dx <= 96 * t - 48 else ink)
        elif icon in ("vector", "matrix", "tokens"):
            rows, cols = {"matrix": (3, 3), "vector": (4, 1), "tokens": (1, 4)}[icon]
            for j in range(rows):
                for k in range(cols):
                    rect(
                        x + 26 * (k - (cols - 1) / 2) - 10,
                        y + 26 * (j - (rows - 1) / 2) - 10,
                        20,
                        20,
                        c if k + j <= t * (rows + cols - 2) else ink,
                        4,
                    )
        elif icon == "scale":
            line([x - 45, y + 32, x + 45, y + 32], ink, 3)
            for j in range(7):
                line(
                    [
                        x - 45 + j * 15,
                        y + 32,
                        x - 45 + j * 15,
                        y + 20 if j % 2 else y + 12,
                    ],
                    ink,
                    3,
                )
            arrow(x, y - 23, x - 45, y - 23, c)
            arrow(x, y - 23, x + 45, y - 23, c)
        elif icon == "layers":
            for offset in (23, 0, -23):
                offset = offset * (0.55 + 0.45 * t)
                d.polygon(
                    points(
                        x - 51,
                        y + offset,
                        x,
                        y + offset - 24,
                        x + 51,
                        y + offset,
                        x,
                        y + offset + 24,
                    ),
                    fill=c if offset < 0 else ink,
                    outline=soft,
                    width=px(3),
                )
        elif icon == "text":
            rect(x - 34, y - 48, 68, 96, paper, 6, ink)
            for j, w in enumerate([32, 44, 44, 24]):
                rect(x - 22, y - 30 + 18 * j, w, 5, c, 2)
        elif icon == "chart":
            for j, h in enumerate([50, 83, 67]):
                rect(
                    x - 42 + j * 32,
                    y + 42 - h * (0.4 + 0.6 * t),
                    20,
                    h * (0.4 + 0.6 * t),
                    c if j == 1 else ink,
                    4,
                )
        elif icon == "gate":
            for dx in (-17, 17):
                rect(x + dx - 5, y - 42, 10, 84, ink)
            if re.search("kapalı|maske", label, re.I):
                arrow(x - 60, y, x - 22, y, c)
                line([x - 9, y - 10, x + 9, y + 10], c, 5)
                line([x - 9, y + 10, x + 9, y - 10], c, 5)
            else:
                arrow(x - 55, y, x + 55, y, c)
        elif icon in ("split", "merge"):
            for a in (-1, 1):
                coords = [x - 44, y, x + 44, y + a * 32]
                if icon == "merge":
                    coords = coords[2:] + coords[:2]
                arrow(*coords, c)
        elif icon == "energy":
            d.polygon(
                points(
                    x + 12,
                    y - 54,
                    x - 38,
                    y + 8,
                    x - 5,
                    y + 8,
                    x - 15,
                    y + 54,
                    x + 39,
                    y - 11,
                    x + 5,
                    y - 11,
                ),
                fill=c,
            )
        elif icon == "search":
            disk(x - 10, y - 10, 34, None, c, 7)
            line([x + 14, y + 14, x + 46, y + 46], ink, 9)
        elif icon == "sum":
            text(x, y, "Σ", 83, c, 110)
        elif icon == "loop":
            d.arc(points(x - 42, y - 42, x + 42, y + 42), -60, 230, c, width=px(7))
            arrow(x - 12, y - 46, x - 28, y - 31, c)
        elif icon == "clock":
            disk(x, y, 44, None, ink, 5)
            line(
                [
                    x + 30 * math.sin(3 * t),
                    y - 30 * math.cos(3 * t),
                    x,
                    y,
                    x - 23,
                    y + 8,
                ],
                c,
                6,
            )
        elif icon == "check":
            disk(x, y, 45, None, ink, 4)
            line([x - 23, y, x - 5, y + 20, x + 26, y - 19], c, 8)
        else:
            arrow(x - 48, y, x + 48, y, c)
        text(
            x,
            y + radius + 37,
            label,
            30,
            c if i == active else ink,
            365 if kind in ("flow", "compare") else 510,
        )
    line([72, 663, 1208, 663], pale, 2)
    line([72, 663, 72 + 1136 * progress, 663], blue, 4)
    return im
