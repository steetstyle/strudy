"""Manim CE vector scenes. All geometry lives here, model plans contain only text and enums."""

import math

import numpy as np
from PIL import ImageDraw

from narrative_video import GREEN, GREY, ICE, INK, LINE, PANEL, PAPER, GOLD, background
from presentation_svg import cues
from studio_art import centered, font


class Motion:
    def __init__(self, p, index, position, total, figure=None):
        from manim import Camera

        self.camera = Camera(
            pixel_width=1120, pixel_height=320, frame_width=14, frame_height=4, background_color=INK
        )
        self.base = background().copy()
        self.figure = None
        if figure is not None:
            self.figure = figure.copy()
            self.figure.thumbnail((430, 320))
        d = ImageDraw.Draw(self.base)
        d.text((54, 46), f'STRUDY   /   {index + 1:02}', font=font(22), fill=GREEN, anchor='lm')
        d.text((1226, 46), f'{position + 1:02}   /   {total:02}', font=font(22), fill=GREY, anchor='rm')
        centered(d, p['label'], 640, 98, 1120, 84, 46, PAPER)
        self.plan = p['motion']
        self.steps = p['steps']
        self.cues = cues(p['speech'], self.steps)
        self.position = position
        self.total = total
        self.objects = []
        self.labels = []
        self.compose()

    def add(self, shape, begin=0, end=0, trace=False):
        self.objects.append((shape, begin, end, trace))

    def label(self, text, x, y, width, height, size=30, color=PAPER):
        # Fit unusually long unbroken terms before painting a layer.
        limit = max(1, int(width * 80))
        parts = []
        for word in text.split():
            while font(13).getlength(word) > limit and len(word) > 1:
                k = len(word) - 1
                while k > 1 and font(13).getlength(word[:k]) > limit:
                    k -= 1
                parts.append(word[:k])
                word = word[k:]
            parts.append(word)
        text = ' '.join(parts)
        self.labels.append((text, 560 + 80 * x, 160 - 80 * y, width * 80, height * 80, size, color))

    def box(self, text, x, y, width, height, start, end, color=ICE):
        from manim import RoundedRectangle

        rect = RoundedRectangle(
            width=width,
            height=height,
            corner_radius=0.13,
            stroke_width=3,
            stroke_color=LINE,
            fill_color=PANEL,
            fill_opacity=1,
        ).move_to([x, y, 0])
        self.add(rect)
        self.add(rect.copy().set_stroke(color).set_fill(color, opacity=0.21), start, end)
        self.label(text, x, y, width - 0.18, height - 0.1)

    def compose(self):
        from manim import Arrow, CurvedArrow, Line, Square, VMobject

        items = self.plan['items']
        op = self.plan['operation']
        n = len(items)
        if op == 'mask':
            size = 3.05 / n
            for i, label in enumerate(items):
                x = (i - (n - 1) / 2) * size
                self.label(str(i + 1), x, 1.73, size - 0.02, 0.45, 24)
                self.label(f'{i + 1}. {label}', -3.27, -x - 0.17, 3, size, 22)
                for j in range(n):
                    visible = j <= i
                    square = Square(side_length=size * 0.89, stroke_width=2, stroke_color=LINE).move_to(
                        [(j - (n - 1) / 2) * size, -x - 0.17, 0]
                    )
                    self.add(square)
                    self.add(
                        square.copy().set_fill(GREEN if visible else GOLD, opacity=0.75),
                        i / n,
                        (i + 0.85) / n,
                    )
            for j, (label, color) in enumerate([('Görülebilir', GREEN), ('Gelecek · kapalı', GOLD)]):
                self.label(label, 4.15, 0.34 - j * 0.88, 4.5, 0.72, 27, color)
        elif op == 'wave':
            # The two traces illustrate relative frequency, never a measured scale.
            for j, (label, color) in enumerate(zip(('Düşük frekans', 'Yüksek frekans'), (ICE, GOLD))):
                y = 0.95 - 1.9 * j
                self.label(label, -4.8, y, 4, 1.4, 26, color)
                self.add(Line([-2.5, y, 0], [6.6, y, 0], stroke_width=2, color=LINE))
                wave = VMobject(color=color, stroke_width=5)
                wave.set_points_as_corners(
                    [
                        [-2.5 + 9 * t, y + 0.68 * math.sin(t * math.tau * (2 + 4 * j)), 0]
                        for t in np.linspace(0, 1, 200)
                    ]
                )
                self.add(wave, 0, 0.94, True)
        elif op == 'parallel':
            for j, (label, color) in enumerate([('Sıralı', GOLD), ('Paralel', GREEN)]):
                y = 0.9 - j * 1.8
                self.label(label, -5.7, y, 2.3, 1, 29, color)
                for i, item in enumerate(items):
                    start, end = (i * 0.55 / n, (i + 1) * 0.55 / n) if not j else (0.62, 0.84)
                    self.box(item, -4.25 + 11 * (i + 0.5) / n, y, 11 / n - 0.12, 1.26, start, end, color)
        elif op in ('facts', 'compare'):
            width = 13.6 / n
            for i, item in enumerate(items):
                x = (i - (n - 1) / 2) * width
                name, value = item.split('=', 1)
                self.label(name, x, 1.12, width - 0.18, 1.22, 30, GREY)
                self.box(
                    value, x, -0.59, width - 0.2, 1.88, i / n, (i + 0.58) / n, (ICE, GOLD, GREEN, ICE)[i]
                )
        elif op in ('split', 'join'):
            split = op == 'split'
            main, others = (items[0], items[1:]) if split else (items[-1], items[:-1])
            sign = 1 if split else -1
            self.box(main, -4.5 * sign, 0, 4.3, 1.65, *((0, 0.18) if split else (0.73, 0.92)), GREEN)
            h = 3.8 / len(others)
            for i, item in enumerate(others):
                y = ((len(others) - 1) / 2 - i) * h
                self.box(item, 4.25 * sign, y, 4.8, h - 0.09, *((0.73, 0.92) if split else (0, 0.18)))
                a, b = [-2.3 * sign, 0, 0], [1.8 * sign, y, 0]
                self.add(Arrow(*((a, b) if split else (b, a)), buff=0.09, color=GOLD), 0.2, 0.7, True)
        else:
            width = 13.5 / n
            xs = [width * (i - (n - 1) / 2) for i in range(n)]
            if op == 'reference':
                a, b = [items.index(self.plan[k]) for k in ('source', 'target')]
                for i, item in enumerate(items):
                    self.box(
                        item,
                        xs[i],
                        -0.72,
                        width - 0.12,
                        1.35,
                        *((0.02, 0.21) if i == a else (0.68, 0.84) if i == b else (2, 3)),
                        GOLD if i == a else GREEN,
                    )
                angle = 4 * math.atan(1.48 / (abs(xs[b] - xs[a]) / 2))
                self.add(
                    CurvedArrow(
                        [xs[a], 0.09, 0],
                        [xs[b], 0.09, 0],
                        angle=angle if a > b else -angle,
                        color=GOLD,
                        tip_length=0.22,
                    ),
                    0.21,
                    0.68,
                    True,
                )
            else:
                for i, item in enumerate(items):
                    self.box(
                        item, xs[i], 0, width - 0.72, 1.94, i / n, (i + 0.5) / n, GREEN if i == n - 1 else ICE
                    )
                    if i:
                        x = xs[i] - 0.5 * width
                        self.add(
                            Arrow([x - 0.31, 0, 0], [x + 0.31, 0, 0], buff=0.02, color=GOLD),
                            (i - 0.5) / n,
                            i / n,
                            True,
                        )

    def frame(self, progress):
        from manim import Create, FadeIn

        active = min(2, sum(t <= progress for t in self.cues[1:]))
        start, end = self.cues[active : active + 2]
        t = (active + (progress - start) / (end - start)) / 3
        objects = []
        for obj, a, b, trace in self.objects:
            if t >= b:
                objects.append(obj)
            elif t > a:
                temp = obj.copy()
                anim = (Create if trace else FadeIn)(temp)
                anim.begin()
                anim.interpolate((t - a) / (b - a))
                objects.append(temp)
        self.camera.reset()
        self.camera.capture_mobjects(objects)
        diagram = self.camera.get_image().convert('RGB')
        draw = ImageDraw.Draw(diagram)
        for label in self.labels:
            centered(draw, *label)
        im = self.base.copy()
        if self.figure is not None:
            from PIL import Image, ImageOps

            figure = ImageOps.expand(self.figure, border=6, fill='white')
            im.paste(figure, (60, 308 - figure.height // 2))
            left = 90 + figure.width
            width = 1220 - left
            height = round(320 * width / 1120)
            im.paste(diagram.resize((width, height), Image.Resampling.LANCZOS), (left, 308 - height // 2))
        else:
            im.paste(diagram, (80, 148))
        d = ImageDraw.Draw(im)
        for j, step in enumerate(self.steps):
            x = 50 + j * 400
            color = (ICE, GOLD, GREEN)[j]
            d.rounded_rectangle(
                (x, 488, x + 380, 566), 16, PANEL, color if active == j else LINE, 4 if active == j else 1
            )
            centered(d, step['focus'], x + 190, 527, 354, 68, 28, color if active == j else GREY)
        centered(d, self.steps[active]['caption'], 640, 616, 1120, 78, 32, PAPER, 'segoeui')
        d.rounded_rectangle((52, 674, 1228, 680), 3, LINE)
        d.rounded_rectangle((52, 674, 52 + 1176 * (self.position + progress) / self.total, 680), 3, GREEN)
        return im

    def svg(self, title):
        """Export the final Manim curves together with all three narration cues."""
        from presentation_svg import svg_text

        parts = [
            '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 720" width="1280" height="720">',
            f'<rect width="1280" height="720" fill="{INK}"/>',
            svg_text(title, 640, 74, 1160, 105, 45, PAPER),
        ]
        for obj, _, end, _ in self.objects:
            if end > 1:
                continue
            for sub in obj.family_members_with_points():
                parts.append(
                    f'<g stroke="{sub.get_stroke_color().to_hex()}" stroke-width="{sub.get_stroke_width()}" fill="{sub.get_fill_color().to_hex()}" fill-opacity="{sub.get_fill_opacity()}">'
                )
                for path in sub.get_subpaths():
                    points = [f'{640 + 80 * x:.2f} {308 - 80 * y:.2f}' for x, y, _ in path]
                    d = (
                        'M'
                        + points[0]
                        + ''.join(' C' + ' '.join(points[k + 1 : k + 4]) for k in range(0, len(points), 4))
                    )
                    parts.append(f'<path d="{d}"/>')
                parts.append('</g>')
        for text, x, y, width, height, size, color in self.labels:
            parts.append(svg_text(text, 80 + x, 148 + y, width, height, size, color))
        for j, step in enumerate(self.steps):
            x = 50 + 400 * j
            color = (ICE, GOLD, GREEN)[j]
            parts.append(
                f'<rect x="{x}" y="484" width="380" height="204" rx="16" fill="{PANEL}" stroke="{color}" stroke-width="2"/>'
            )
            parts.append(svg_text(step['focus'], x + 190, 533, 350, 72, 27, color))
            parts.append(svg_text(step['caption'], x + 190, 625, 344, 110, 23, PAPER))
        return ''.join(parts) + '</svg>'
