"""Draw the model's numerical examples with a shared, deterministic time axis."""

import math
import re
from PIL import Image, ImageDraw
from slide_drawing import face
from functools import lru_cache
from PIL import ImageFont


@lru_cache(maxsize=100)
def symbols(size):
    for name in ("Arial Unicode.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return face(size)


def clamp(x):
    return max(0, min(1, x))


def ease(x):
    t = clamp(x)
    return t * t * (3 - 2 * t)


def number(s):
    m = re.search(r"[-−]?\d+(?:[.,]\d+)*", s)
    if not m:
        return None
    val = m[0].replace("−", "-")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+", val):
        val = val.replace(".", "")
    try:
        return float(val.replace(",", "."))
    except ValueError:
        return None


def draw_motion(width, page, m, t, dark):
    k = width / 1280

    def px(x):
        return round(x * k)

    paper, ink, muted, line, blue, green, orange, tint = (
        (
            "#0e1c31",
            "#f3f7ff",
            "#b6c6dd",
            "#354965",
            "#82b9ff",
            "#56dfbf",
            "#ffbb75",
            "#192e49",
        )
        if dark
        else (
            "#fafbf9",
            "#122b45",
            "#526981",
            "#d6e0e7",
            "#155cc0",
            "#007c6c",
            "#ba4818",
            "#eaf1f9",
        )
    )
    im = Image.new("RGB", (width, px(720)), paper)
    d = ImageDraw.Draw(im)

    def rect(x, y, w, h, c, r=10, edge=None):
        d.rounded_rectangle(
            tuple(map(px, [x, y, x + w, y + h])),
            px(min(r, h / 2, w / 2)),
            fill=c,
            outline=edge,
            width=max(1, px(2)),
        )

    def path(points, c=ink, w=3):
        d.line([(px(x), px(y)) for x, y in points], c, max(1, px(w)), joint="curve")

    def dot(x, y, r, c):
        d.ellipse(tuple(map(px, [x - r, y - r, x + r, y + r])), c)

    def txt(x, y, s, size=30, c=ink, limit=1100, anchor="mm"):
        s = s.replace("⊛", "∗").replace("‖", "∥")
        font = symbols if re.search(r"[✓₀-₉⁰⊙␣∥∑∗Σ]", s) else face
        f = font(px(size))
        length = d.textlength(s, font=f)
        if length > px(limit):
            f = font(max(9, int(px(size) * px(limit) / length)))
        d.text(
            (px(x), px(y)),
            s,
            font=f,
            fill=c,
            anchor=anchor,
            stroke_width=1 if font == symbols else 0,
        )

    mode = m["mode"]
    rows = m["rows"]
    n = len(rows)
    t = clamp(t)
    u = clamp(t * 1.08)

    def stage(i, count=n):
        return ease(u * count - i)

    txt(64, 51, "STRUDY    /    UYGULAMA", 18, blue, 460, "lm")
    txt(1216, 51, f"{page:02}", 21, muted, 110, "rm")
    rect(64, 88, 1152, 4, line, 2)
    rect(64, 88, max(1, 1152 * t), 4, blue, 2)
    txt(64, 147, m["title"], 46, ink, 1140, "lm")
    rect(62, 605, 1156, 78, tint, 16)
    rect(62, 605, 7, 78, green, 3)
    txt(640, 644, m["takeaway"], 29, ink, 1090)
    if mode in ("energy", "fall"):
        h, g = m["physics"]
        f = u * u
        y = 243 + 285 * f
        path([(120, 244), (120, 528)], muted)
        for j in range(6):
            a = 244 + j * 57
            path([(110, a), (137, a)], muted)
        path([(100, 554), (478, 554)], ink, 5)
        for j in range(9):
            dot(325, 243 + 285 * (j / 8) ** 2, 5, line)
        dot(325, y, 25, orange)
        dot(318, y - 8, 6, paper)
        txt(215, y, f"{h * (1 - f):.1f} m".replace(".", ","), 26, blue, 130)
        txt(
            855,
            250,
            ("v = " + f"{math.sqrt(2 * g * h) * u:.1f}" + " m/s").replace(".", ","),
            44,
            blue,
        )
        for j, (s, v, c) in enumerate(
            [("Potansiyel enerji", 1 - f, green), ("Hareket enerjisi", f, orange)]
        ):
            a = 350 + 115 * j
            txt(565, a, s, 26, ink, 440, "lm")
            txt(1145, a, f"%{100 * v:.0f}", 26, c, 130, "rm")
            rect(565, a + 30, 580, 25, line)
            rect(565, a + 30, max(1, 580 * v), 25, c)
    elif mode == "mask":
        labels = [r[0] for r in rows]
        a = min(68, 308 / n)
        b = min(n - 1, int(u * n))
        for j, label in enumerate(labels):
            txt(335 + 156 * j, 225, label, 26, blue, 140)
            y = 273 + j * a
            txt(206, y, label, 25, ink, 151, "rm")
            for i in range(n):
                x = 335 + 156 * i
                rect(
                    x - 74, y - a * 0.43, 148, a * 0.86, green if i <= j <= b else tint
                )
                txt(x, y, "✓" if i <= j else "×", 29, paper if i <= j <= b else muted)
            if j == b:
                dot(234, y, 7, orange)
    elif mode == "tokens":
        step = 1090 / n
        for i, r in enumerate(rows):
            x = 640 + (i - (n - 1) / 2) * (55 + (step - 55) * ease(u * 2))
            y = 310
            if u > 0.44:
                rect(x - step * 0.43, y - 50, step * 0.86, 100, tint, 12)
            txt(x, y, r[0], 45, blue, step * 0.8)
            v = ease((u - 0.35) * 2.3 - i * 0.5 / n)
            if v:
                path([(x, 370), (x, 370 + 80 * v)], green)
                dot(x, 370 + 80 * v, 6, green)
                txt(x, 483, " ".join(r[1:]), 33, green, step * 0.9)
        txt(640, 220, "Metin parçaları", 23, muted)
        txt(640, 555, "Sözlük numaraları", 23, muted)
    elif mode == "curve":

        def point(x):
            return (379 + x * 69, 475 - x / (1 + math.exp(-x)) * 60)

        path([(90, 475), (680, 475)], muted, 2)
        path([(379, 220), (379, 550)], muted, 2)
        pts = [point(i / 25) for i in range(-100, 101)]
        path(pts, line, 5)
        j = int(200 * clamp(t * 1.5))
        if j:
            path(pts[: j + 1], blue, 6)
        x, y = pts[j]
        path([(x, 475), (x, y)], orange)
        dot(x, y, 9, orange)
        for a in [-4, -2, 0, 2, 4]:
            txt(379 + 69 * a, 544, str(a), 21, muted)
        for i, r in enumerate(rows):
            a = 240 + 315 * (i + 0.5) / n
            txt(
                956,
                a - 23,
                r[0],
                23,
                orange if i == min(n - 1, int(n * t)) else green,
                422,
            )
            txt(956, a + 16, "  ".join(r[1:]), 29, ink, 443)
    elif mode == "bars":
        values = [number(r[1]) for r in rows]
        high = max(1e-6, max(map(abs, values)))
        for i, (r, val) in enumerate(zip(rows, values)):
            y = 212 + 364 * (i + 0.5) / n
            txt(347, y, r[0], 28, ink, 275, "rm")
            rect(371, y - 17, 598, 34, tint)
            c = blue if i % 2 == 0 else green
            rect(
                371,
                y - 17,
                max(2, 598 * abs(val) / high * ease(1.45 * u - 0.4 * i / n)),
                34,
                c,
            )
            txt(1000, y, " ".join(r[1:]), 31, c, 195, "lm")
    elif mode == "layers":
        for i, r in enumerate(rows):
            count = int(number(r[1]))
            y = 212 + 364 * (i + 0.5) / n
            txt(80, y - 52, r[0], 27, ink, 920, "lm")
            txt(
                1200,
                y - 52,
                f"{min(count, 1 + int(u * count))} / {count}",
                27,
                blue,
                180,
                "rm",
            )
            for j in range(count):
                w = 1120 / count
                rect(
                    80 + j * w, y - 12, w * 0.8, 65, blue if j <= u * count else line, 5
                )
    elif mode == "matrix":
        cols = max(len(r) - 1 for r in rows)
        size = 865 / cols
        for i, r in enumerate(rows):
            y = 211 + 358 * (i + 0.5) / n
            txt(315, y, r[0], 27, ink, 250, "rm")
            for j, cell in enumerate(r[1:]):
                v = ease(u * (n + 0.5) - i - 0.5 * j / cols)
                x = 345 + size * j
                h = min(80, 295 / n)
                rect(x, y - h / 2, size - 8, h, tint, 10)
                if v:
                    rect(x, y + h / 2 - 6, max(1, (size - 8) * v), 6, green, 3)
                if v or not i:
                    txt(
                        x + (size - 8) / 2,
                        y - 40 * (1 - v) if i else y,
                        cell if cell != "_" else "·",
                        32,
                        blue if v else muted,
                        size - 20,
                    )
                else:
                    dot(x + size / 2, y, 4, line)
    elif mode == "parallel":
        split = m.get("fanout", 0)
        if split:
            u = clamp(t / split if t < split else (t - split) / (1 - split))
        for i, r in enumerate(rows):
            if i and t < split:
                continue
            y = 212 + 364 * (i + 0.5) / n
            if split and i == 0:
                y += (394 - y) * (1 - ease((t - split) / 0.07))

            c = (green, blue, orange)[i % 3]
            txt(72, y, r[0], 27, c, 215, "lm")
            path([(312, y), (1182, y)], line, 4)
            path([(312, y), (312 + 870 * u, y)], c, 4)
            for j, s in enumerate(r[1:]):
                count = len(r) - 1
                x = 348 + 800 * j / max(1, count - 1)
                w = min(315, 756 / count)
                if j == 0:
                    x += 64
                elif j == count - 1:
                    x -= 70
                rect(
                    x - w / 2,
                    y - 28,
                    w,
                    56,
                    paper,
                    12,
                    c if u >= j / max(1, count - 1) else line,
                )
                txt(x, y, s, 24, ink, w - 18)
            dot(312 + 870 * u, y + 29, 7, c)
    elif mode == "memory":
        txt(290, 229, "Bellek tablosu", 25, blue, 430)
        for a in range(5):
            for b in range(6):
                x, y = 135 + b * 54, 271 + a * 54
                rect(x, y, 47, 47, tint, 6)
                v = ease(u * 6 - a - 0.2 * b)
                if v:
                    rect(
                        x + 4, y + 4, 39 * v, 39, green if a + 1 <= u * 6 else orange, 4
                    )
        for i, r in enumerate(rows):
            y = 210 + 364 * (i + 0.5) / n
            c = orange if i == min(n - 1, int(u * n)) else blue if stage(i) else muted
            dot(551, y, 7, c)
            txt(579, y - 17, r[0], 21, c, 585, "lm")
            txt(579, y + 13, "  ".join(r[1:]), 26, ink, 623, "lm")
    elif mode == "scan":
        for i, r in enumerate(rows):
            y = 210 + 364 * (i + 0.5) / n
            txt(78, y, r[-1], 26, muted, 405, "lm")
            s = r[0]
            f = face(px(min(42, 800 // max(1, len(s)))))

            def advance(a):
                return d.textlength(a, font=f) / k

            x = 877 - advance(s) / 2
            a = s.rfind(r[1])
            v = stage(i)
            if a >= 0 and v > 0.8:
                rect(
                    x + advance(s[:a]) - 5,
                    y - 35,
                    advance(r[1]) + 10,
                    70,
                    tint,
                    7,
                    green,
                )
            d.text((px(x), px(y)), s, font=f, fill=ink, anchor="lm")
            path([(x, y + 40), (x + advance(s) * v, y + 40)], orange, 4)
    else:
        # Equations build downwards. Loops also return their result to the input.
        loop = mode == "loop"
        left = 155 if loop else 105
        end = 1125 if loop else 1190
        h = 365 / n
        ys = [210 + h * (i + 0.5) for i in range(n)]
        path([(left, ys[0]), (left, ys[-1])], line, 5)
        v = clamp(u * 1.1) if loop else u
        path([(left, ys[0]), (left, ys[0] + (ys[-1] - ys[0]) * v)], green, 5)
        if loop:
            route = [
                (end, ys[-1]),
                (1202, ys[-1]),
                (1202, 206),
                (77, 206),
                (77, ys[0]),
                (left, ys[0]),
            ]
            path(route, line, 3)
            p = clamp((u - 0.7) / 0.3) * (len(route) - 1)
            j = min(int(p), len(route) - 2)
            dot(
                *(a + (b - a) * (p - j) for a, b in zip(route[j], route[j + 1])),
                8,
                orange,
            )
        for i, (r, y) in enumerate(zip(rows, ys)):
            p = ease(u * n - i)
            active = i == min(n - 1, int(u * n))
            c = green if p > 0 else muted
            dot(left, y, 19, c if not active else orange)
            txt(left, y, str(i + 1), 19, paper, 32)
            txt(left + 44, y, r[0], 27, ink if p else muted, 283, "lm")
            entries = r[1:]
            a = left + 347
            w = (end - a) / len(entries)
            for j, s in enumerate(entries):
                x = a + w * j
                rect(
                    x,
                    y - min(38, h * 0.42),
                    w - 8,
                    min(76, h * 0.84),
                    tint if p else paper,
                    9,
                )
                if mode == "table" or p or not i:
                    txt(
                        x + w / 2 - 4,
                        y + (1 - p) * 11 if mode != "table" else y,
                        s,
                        33 if n <= 4 else 27,
                        blue if p else muted,
                        w - 32,
                    )
                else:
                    path([(x + 10, y), (x + w - 20, y)], line, 2)
                if p:
                    rect(
                        x,
                        y + min(38, h * 0.42) - 4,
                        max(1, (w - 8) * p),
                        4,
                        orange if active else green,
                        2,
                    )
    return im
