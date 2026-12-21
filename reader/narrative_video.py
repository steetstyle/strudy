"""Render a narrated manuscript in order. Cache completed chapters for restart."""

import hashlib
import json
import math
import re
import subprocess as sp
import wave
from contextlib import ExitStack
from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw
from common import OUTPUT, ffmpeg, read_json, write_json
from studio_art import font, centered
from illustrated import MODEL, stamp
from illustrated_paragraphs import blocks, clip

RENDER_VERSION = 'raw-v0-1'
FPS = 12
RATE = 48000
W, H = 1280, 720
INK, PANEL, PAPER = '#0a1929', '#132e43', '#fff6e7'
ICE, GOLD, GREEN, GREY = '#69d5ff', '#ffb277', '#80ebc4', '#a7becf'
LINE = '#375469'


def ease(v):
    v = max(0, min(1, v))
    return v * v * (3 - 2 * v)


@lru_cache(1)
def background():
    im = Image.new('RGB', (W, H), INK)
    d = ImageDraw.Draw(im)
    for x in range(14, W, 30):
        for y in range(130, 585, 30):
            d.point((x, y), LINE)
    return im


def art(p, index, position, progress, total, figure=None, layers=()):
    im = background().copy()
    d = ImageDraw.Draw(im)
    d.text((60, 55), f'STRUDY    /    {index + 1:02}', font=font(24), fill=GREEN, anchor='lm')
    centered(d, p['label'], 640, 132, 1120, 94, 48, PAPER)
    left, right = p['left'], p['right']
    switch = ease((progress - 0.35) * 4)
    phase = progress * math.tau
    mode = p['kind']

    def circle(x, y, r, c, fill=INK):
        d.ellipse((x - r, y - r, x + r, y + r), fill, c, 3)

    def ray(a, b, t, c=ICE):
        x, y = a
        xx, yy = b
        d.line((x, y, xx, yy), LINE, 3)
        end = (x + (xx - x) * t, y + (yy - y) * t)
        d.line((a, end), c, 4)
        circle(*end, 6, c, c)

    def arc(x, x2, y, h, t, c):
        pts = []
        for step in range(61):
            k = t * step / 60
            pts.append((x + (x2 - x) * k, y - 4 * h * k * (1 - k)))
        d.line(pts, c, 4, joint='curve')
        circle(*pts[-1], 6, c, c)

    if layers:
        for j, layer in enumerate(layers):
            alpha = 1 if j == 0 else ease((progress - 0.8 * j / len(layers)) * 6)
            if alpha:
                mask = layer.getchannel('A')
                if alpha < 1:
                    mask = mask.point(lambda a: a * alpha)
                im.paste(layer, (60, 184 + round(12 * (1 - alpha))), mask)
    elif figure is not None:
        d.rounded_rectangle((56, 190, 773, 617), 22, '#ffffff')
        im.paste(figure, (414 - figure.width // 2, 403 - figure.height // 2))
        centered(d, left, 1007, 320, 388, 141, 36, ICE)
        centered(d, right, 1007, 490, 388, 141, 36, GREEN if switch > 0.45 else GREY)
    else:
        if mode == 'wave':
            for row, c in enumerate((ICE, GOLD)):
                y = 300 + 134 * row
                d.line((129, y, 1151, y), LINE, 2)
                pts = [
                    (x, y - 59 * math.sin(x * (row + 1) * 0.012 + phase + row * math.pi / 2))
                    for x in range(130, 1152, 3)
                ]
                d.line(pts, c, 5)
                circle(*pts[int(progress * (len(pts) - 1))], 9, c, c)
        elif mode == 'attention':
            source = 5
            for i in range(5):
                x = 160 + i * 192
                c = ICE if i == 0 else GOLD if i == 4 else LINE
                arc(1120, x, 447, 195 - i * 36, ease(progress * 3.2 - i * 0.17), c)
            for j in range(6):
                x = 160 + j * 192
                c = GREEN if j == source else ICE if j == 0 else GOLD if j == 4 else GREY
                circle(x, 447, 29, c, PANEL)
                d.text((x, 447), str(j + 1), font=font(21), fill=c, anchor='mm')
        elif mode == 'sequence':
            for j in range(7):
                x = 154 + j * 162
                if j < 6:
                    ray((x + 33, 362), (x + 129, 362), ease(progress * 7 - j))
                c = GOLD if j <= progress * 7 else LINE
                circle(x, 362, 32, c)
                d.text((x, 362), str(j + 1), font=font(24), fill=c, anchor='mm')
            circle(154 + 972 * progress, 287, 10, GOLD, GOLD)
        elif mode == 'layers':
            for j in range(2):
                x = 212 + j * 552
                for k in range(5):
                    c = ICE if not j else GREEN
                    y = 453 - k * 49
                    t = ease(progress * 14 - k - j * 5)
                    d.rounded_rectangle((x, y, x + 300, y + 36), 10, PANEL, LINE, 2)
                    if t > 0.05:
                        d.rounded_rectangle((x, y, x + 300 * t, y + 36), 10, c)
            ray((521, 272), (753, 448), switch, GOLD)
        elif mode == 'compare' or mode == 'plot':
            for j in range(2):
                x = 360 + j * 560
                c = ICE if j == 0 else GREEN
                a = ease(progress * 3 - j)
                for k in range(4):
                    r = 44 + k * 23
                    d.arc((x - r, 353 - r, x + r, 353 + r), -110, -110 + 290 * a, fill=c, width=4)
                circle(x, 353, 21, c, c)
            d.line((670, 245, 610, 461), GOLD, 5)
        else:
            for j in range(4):
                x = 185 + j * 303
                if j < 3:
                    ray((x + 55, 356), (x + 248, 356), ease(progress * 4 - j), GOLD)
                c = ICE if j < 2 else GREEN
                circle(x, 356, 48, c if j <= progress * 4 else LINE, PANEL)
                circle(x, 356, 10 + 12 * ease(progress * 4 - j), c, c)
        centered(d, left, 355, 557, 525, 110, 34, ICE)
        centered(d, right, 925, 557, 525, 110, 34, GREEN if switch > 0.45 else GREY)
    d.rounded_rectangle((60, 662, 1220, 668), 3, LINE)
    d.rounded_rectangle((60, 662, 60 + 1160 * (position + progress) / total, 668), 3, GREEN)
    return im


def diagram(pdf, page):
    """Locate an actual figure or a table by its caption and whitespace."""
    import pypdfium2

    with pypdfium2.PdfDocument(pdf) as doc:
        p = doc[page - 1]
        tp = p.get_textpage()
        text = tp.get_text_range()
        m = re.search(r'(?im)^(figure|şekil|table|tablo)\s*\d+[.:]', text)
        if not m:
            return
        im = p.render(scale=2).to_pil().convert('RGB')
        y = round((p.get_height() - tp.get_charbox(m.start())[3]) * 2)
        table = m[1].lower() in ('table', 'tablo')
        if table:
            grey = np.asarray(im.convert('L'))
            rules = np.flatnonzero((grey < 160).sum(axis=1) > 0.31 * im.width)
            rules = rules[rules > y]
            if len(rules) < 2:
                return
            top, bottom = rules[0] - 6, rules[-1] + 8
        else:
            top, bottom = 0, y - 10
        if bottom - top < 80:
            return
        im = im.crop((0, top, im.width, bottom))
        box = im.convert('L').point(lambda x: 255 if x < 200 else 0).getbbox()
        if not box:
            return
        im = im.crop(box)
        im.thumbnail((690, 405), Image.Resampling.LANCZOS)
        return im


def timing(source, p, last, language='tr', narrator='v0'):
    import soundfile as sf

    if language == 'tr' and narrator == 'v0':
        # Preserve the complete original 16-bit take. Only append inter-take silence.
        pcm, rate = sf.read(source, dtype='int16')
        if rate != RATE or pcm.ndim != 1 or not np.any(pcm):
            raise ValueError('Invalid raw narration')
        gap = 0.48 if last else 0.36 if p['speech'].endswith('?') else 0.26
        frames = math.ceil((len(pcm) / rate + gap) * FPS)
        count = frames * (rate // FPS)
        return (
            pcm.astype('<i2', copy=False).tobytes() + bytes(2 * (count - len(pcm))),
            len(pcm) / rate,
            frames,
        )
    x, rate = sf.read(source, dtype='float32')
    assert rate == RATE and x.ndim == 1
    # Preserve low-volume consonants and breath around speech.
    hot = np.flatnonzero(np.abs(x) > 0.008)
    if not len(hot):
        raise ValueError('Silent paragraph')
    x = x[max(0, hot[0] - 4800) : hot[-1] + 7200]
    if language == 'tr':
        from lecture_pacing import pace

        x = pace(x, rate, p['speech'], narrator)
    x = x - x.mean()
    if language == 'tr':
        # One linear gain per take. Keep peaks and breaths in their original ratio.
        x *= min(0.086 / max(float(np.std(x)), 1.0e-5), 0.94 / max(float(np.max(np.abs(x))), 1.0e-5))
    else:
        x = 0.96 * np.tanh(x * (0.103 / max(float(np.std(x)), 1e-5)))
    fade = np.linspace(0, 1, min(len(x) // 2, round(rate * 0.008)))
    if len(fade):
        x[: len(fade)] *= fade
        x[-len(fade) :] *= fade[::-1]
    gap = 0.38 if last else 0.28 if p['speech'].endswith('?') else 0.13
    if language == 'tr':
        gap = 0.55 if last else 0.43 if p['speech'].endswith('?') else 0.32
    frames = math.ceil((len(x) / rate + gap) * FPS)
    count = frames * (RATE // FPS)
    return (x * 32767).astype('<i2').tobytes() + bytes(2 * (count - len(x))), len(x) / rate, frames


def render_inputs(work, i, folder, version=RENDER_VERSION):
    chapter = read_json(work / f'final-{i:04}.json')
    plan = list(blocks(chapter))
    outline = read_json(work / 'outline.json')
    language = outline.get('language', 'tr')
    narrator = outline.get('narrator', 'v0')
    paths = [clip(work, p['speech'], narrator, language) for p in plan]
    digest = hashlib.sha256((version + language + narrator + str(chapter)).encode())
    if any(p.get('kind')=='slide' for p in plan):
        from slide_alignment import VERSION, REVISION
        digest.update(('slide-review-3-clear-v0'+VERSION+REVISION).encode())
        if any('çarpı' in p['speech'].lower() and 'eşittir' in p['speech'].lower() for p in plan):
            digest.update(b'column-operations-1')
        checked = work / 'focus-review' / f'page-{i:04}.json'
        if checked.exists():
            decisions = read_json(checked)
            if [p['speech'] for p in plan] != [p['speech'] for p in decisions]:
                raise ValueError('Stale slide review')
            for p, result in zip(plan, decisions, strict=True):
                p['review'] = result['review']
            digest.update(checked.read_bytes())
    for path in paths:
        with path.open('rb') as audio:
            digest.update(hashlib.file_digest(audio, 'sha256').digest())
    uid = digest.hexdigest()[:16]
    stem = folder / f'part-{i:04}-{uid}'
    return stem, chapter, plan, paths, language, narrator


def track_entry(start, label):
    if isinstance(label, dict):
        scene = label["scene"]
        if "motion" in scene:
            motion = scene["motion"]
            a, b = label["interval"]
            rows = motion["rows"]
            return dict(fraction=start, focus="", diagram=motion["title"],
                        highlight=rows[int(a*len(rows))][0], animation=motion["mode"],
                        interval=[a,b])
        active = label.get("active", scene["hit"][label["step"]])
        return dict(fraction=start, focus="", diagram=scene["title"],
                    highlight=scene["abc"[active]]["label"])
    return dict(fraction=start, focus=label)


def encode(work, pdf, i, folder, version=RENDER_VERSION):
    stem, chapter, plan, paths, language, narrator = render_inputs(work, i, folder, version)
    slides = all(p['kind'] == 'slide' for p in plan)
    extensions = ('.json', '.wav', '.mp4', '.mix.wav') if slides else ('.json', '.wav', '.mp4')
    if all(stem.with_suffix(ext).exists() for ext in extensions) and (
        i or (folder / 'poster.png').exists()
    ):
        return stem
    figure = (
        diagram(pdf, chapter['page'])
        if any(p['kind'] != 'slide' and (not p.get('steps') or p.get('show_figure')) for p in plan)
        else None
    )
    cmd = [
        ffmpeg(),
        '-loglevel',
        'error',
        '-y',
        '-f',
        'rawvideo',
        '-pix_fmt',
        'rgb24',
        '-s',
        '1920x1080' if slides else '1280x720',
        '-r',
        str(FPS),
        '-i',
        '-',
        '-c:v',
        'libx264',
        '-threads',
        '5',
        '-preset',
        'veryfast',
        '-crf',
        '16' if slides else '19',
        '-pix_fmt',
        'yuv420p',
        '-an',
        str(stem.with_suffix('.mp4')),
    ]
    frames = 0
    rows = []
    with (
        ExitStack() as stack,
        wave.open(str(stem.with_suffix('.wav')), 'wb') as wav,
        sp.Popen(cmd, stdin=sp.PIPE) as proc,
    ):
        wav.setparams((1, 2, RATE, 0, 'NONE', 'NONE'))
        if slides:
            from slide_sound import balanced_take, clear_voice
            mix = stack.enter_context(wave.open(str(stem.with_suffix('.mix.wav')), 'wb'))
            mix.setparams(wav.getparams())
        for j, (p, path) in enumerate(zip(plan, paths)):
            raw, seconds, n = timing(path, p, j == len(plan) - 1, language, narrator)
            wav.writeframes(raw)
            rows.append(
                dict(
                    start=frames / FPS,
                    end=frames / FPS + seconds,
                    text=p['speech'],
                    section=i,
                    emphasis=[],
                    src=j,
                    page=chapter['page'],
                    label=p['label'],
                )
            )
            if slides:
                clear = language == 'tr' and narrator == 'v0'
                audio, rows[-1]['sound'] = balanced_take(clear_voice(raw, RATE) if clear else raw, RATE)
                if clear and rows[-1]['sound']:
                    rows[-1]['sound']['profile'] = 'clear-v0'
                mix.writeframes(audio)
            # Reveal the illustration once per page and again for explicit figure cues.
            show = (
                figure
                if j == 0
                or p['kind'] == 'document'
                or re.search(r'tablo|şekil|figure|table', p['label'], re.I)
                else None
            )
            layers = ()
            presenter = None
            if p['kind'] == 'slide':
                from slide_lecture import Slide

                from slide_alignment import align_pcm
                from slide_focus import speech_track

                alignment = align_pcm(work, raw[:2 * round(seconds * RATE)], RATE, p['speech'])
                words = alignment['words']
                presenter = Slide(pdf, chapter['page'] - 1, p['label'], j, len(plan),
                                  p['speech'], p.get('focus_lines'), words, seconds, width=1920 if slides else 1280,
                                  checks=p.get('review'))
                rows[-1]['wordTrack'] = words
                rows[-1]['wordSpots'] = len(presenter.spots)
                rows[-1]['speechTrack'] = speech_track(p['speech'], words, seconds)
                rows[-1]['focusTrack'] = [
                    track_entry(start, label)
                    for start, _, label in presenter.track
                ]
            elif p.get('steps'):
                from presentation_svg import Presentation

                if p.get('motion'):
                    from manim_board import Motion

                    presenter = Motion(p, i, j, len(plan), figure if p.get('show_figure') else None)
                else:
                    presenter = Presentation(p, i, j, len(plan))
                if language == 'tr':
                    from lecture_pacing import align_reveals

                    samples = np.frombuffer(raw, dtype='<i2', count=round(seconds * RATE)).astype('float32')
                    presenter.cues = align_reveals(presenter.cues, samples, RATE)
                rows[-1]['steps'] = [
                    dict(fraction=frac, focus=step['focus']) for step, frac in zip(p['steps'], presenter.cues)
                ]
            elif p.get('svg'):
                from narrative_svg import layers as rasterize

                layers = list(rasterize(p['svg']))
            for f in range(n):
                k = min(1, f / (seconds * FPS))
                frame = presenter.frame(k) if presenter else art(p, i, j, k, len(plan), show, layers)
                if not (i or j or f):
                    frame.save(folder / 'poster.png')
                proc.stdin.write(frame.tobytes())
            frames += n
        proc.stdin.close()
        if proc.wait():
            raise RuntimeError(stem)
    write_json(stem.with_suffix('.json'), dict(rows=rows, frames=frames, title=chapter['title']))
    print('Video', i, round(frames / FPS, 1), flush=True)
    return stem


def publish(work, pdf, key):
    import shutil

    folder = work / 'render'
    folder.mkdir(exist_ok=True)
    total = len(read_json(work / 'parts.json'))
    first = read_json(work / 'final-0000.json')
    if any(p.get('kind') == 'slide' for p in first['paragraphs']):
        from slide_review import prepare_review
        prepare_review(work, pdf)
    paths = [encode(work, pdf, i, folder) for i in range(total)]
    outline = read_json(work / 'outline.json')
    rows = []
    sections = []
    frames = 0
    for path in paths:
        chapter = read_json(path.with_suffix('.json'))
        sections.append(dict(label=chapter['title'], start=frames / FPS, question='', route=[]))
        for r in chapter['rows']:
            rows.append(dict(r, start=frames / FPS + r['start'], end=frames / FPS + r['end']))
        frames += chapter['frames']
    duration = frames / FPS
    for ext in ('.mp4', '.wav'):
        (folder / f'{ext}.list').write_text(''.join(f"file '{p.name}{ext}'\n" for p in paths))
    audio_list = '.wav.list'
    if all(path.with_suffix('.mix.wav').exists() for path in paths):
        audio_list = '.mix.wav.list'
        (folder / audio_list).write_text(''.join(f"file '{p.name}.mix.wav'\n" for p in paths))
    cmd = [
        ffmpeg(),
        '-loglevel',
        'error',
        '-y',
        '-f',
        'concat',
        '-i',
        '.mp4.list',
        '-f',
        'concat',
        '-i',
        audio_list,
        '-map',
        '0:v',
        '-map',
        '1:a',
        '-c:v',
        'copy',
        '-c:a',
        'aac',
        '-b:a',
        '192k',
        '-movflags',
        'faststart',
        'video.mp4',
    ]
    sp.run(cmd, cwd=folder, check=True)
    sp.run(
        [ffmpeg(), '-loglevel', 'error', '-y', '-i', 'video.mp4', '-vn', '-c:a', 'copy', 'audio.m4a'],
        cwd=folder,
        check=True,
    )
    check = json.loads(
        sp.check_output(
            [
                ffmpeg('ffprobe'),
                '-v',
                'error',
                '-show_entries',
                'stream=duration',
                '-of',
                'json',
                str(folder / 'video.mp4'),
            ]
        )
    )
    measured = [float(s['duration']) for s in check['streams']]
    if len(measured) != 2 or max(abs(t - duration) for t in measured) > 0.15:
        raise ValueError((measured, duration))
    captions = []
    for row in rows:
        track = row.get('speechTrack') or [dict(fraction=0,text=row['text'])]
        duration_s = row['end'] - row['start']
        times = [row['start'] + t['fraction'] * duration_s for t in track] + [row['end']]
        for t, start, end in zip(track, times, times[1:]):
            if 'endFraction' in t:
                end = row['start'] + t['endFraction'] * duration_s
            captions.append(f'{stamp(start)} --> {stamp(end)}\n{t["text"]}')
    text = 'WEBVTT\n\n' + '\n\n'.join(captions)
    (folder / 'captions.vtt').write_text(text + '\n', encoding='utf-8')
    title = outline['title']
    (folder / 'transcript.txt').write_text(
        title
        + '\n\n'
        + '\n\n'.join(
            s['label'] + '\n\n' + '\n\n'.join(r['text'] for r in rows if r['section'] == i)
            for i, s in enumerate(sections)
        ),
        encoding='utf-8',
    )
    root = OUTPUT / 'updated/illustrated'
    url = f'/output/updated/illustrated/{key}/'
    # Changing a recording or focus cue must invalidate previously buffered media.
    revision = hashlib.sha256(''.join(part.name for part in paths).encode()).hexdigest()[:16]
    language = outline.get('language', 'tr')
    lesson = dict(
        illustrated=True,
        longForm=True,
        language=language,
        sourceLanguage=outline.get('source'),
        title=title,
        revision=revision,
        video=url + 'video.mp4',
        poster=url + 'poster.png',
        captions=url + 'captions.vtt',
        model=MODEL + ' · VoxCPM2 · MLX',
        narrator=outline.get('narrator'),
        motionModel=outline.get('motionModel'),
        duration=duration,
        rows=rows,
        sections=sections,
        audit=dict(sentences=len(rows), cues=len(captions), avError=abs(measured[0] - measured[1])),
    )
    write_json(folder / 'lesson.json', lesson)
    dest = root / key
    dest.mkdir(parents=True, exist_ok=True)
    for file in ['video.mp4', 'audio.m4a', 'transcript.txt', 'poster.png', 'captions.vtt', 'lesson.json']:
        tmp = dest / ('.' + file)
        shutil.copyfile(folder / file, tmp)
        tmp.replace(dest / file)
    index = root / 'index.json'
    prior = read_json(index) if index.exists() else []
    write_json(index, [dict(id=key, title=title, duration=duration)] + [e for e in prior if e['id'] != key])
    print(dest, round(duration, 2), len(rows), lesson['audit'], flush=True)


def export_boards(work, dest):
    """Write one standalone editable SVG per narrated block without including the source."""
    from zipfile import ZIP_DEFLATED, ZipFile

    temp = dest.with_suffix('.tmp.zip')
    with ZipFile(temp, 'w', compression=ZIP_DEFLATED) as archive:
        for i in range(len(read_json(work / 'parts.json'))):
            plan = list(blocks(read_json(work / f'final-{i:04}.json')))
            for j, p in enumerate(plan):
                if p.get('motion'):
                    from manim_board import Motion

                    svg = Motion(p, i, j, len(plan)).svg(p['label'])
                elif p.get('steps'):
                    from presentation_svg import board

                    svg = board(p['steps'])
                else:
                    continue
                archive.writestr(f'{i + 1:02}/{j + 1:03}.svg', svg)
    temp.replace(dest)
