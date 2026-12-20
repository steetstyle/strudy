"""Draw local diagram plates and animate their original, timed narration."""
from __future__ import annotations

import math
import os
import subprocess
from functools import lru_cache

from PIL import Image, ImageDraw, ImageFont
from common import ffmpeg

W, H, FPS = 720, 1280, 15
INK, PAPER, MINT = '#113931', '#fff9e9', '#c6f0aa'
LEAF, AMBER, BLUE = '#25624e', '#ffac7c', '#abdfea'
PALETTE = (MINT, AMBER, BLUE, '#f3da84', '#d1c6f5', '#9de3c5')


@lru_cache(maxsize=64)
def font(size, face='segoeuib'):
    try:
        return ImageFont.truetype(face + '.ttf', size)
    except OSError:
        for name in ("DejaVuSans.ttf", "Arial Bold.ttf" if face.endswith("b") else "Arial.ttf"):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
        return ImageFont.load_default(size)


def centered(draw, text, x, y, width, height, size, color, face='segoeuib'):
    for pts in range(size, 11, -1):
        f = font(pts, face)
        rows = []
        for w in text.split():
            if rows and f.getlength(rows[-1]+' '+w) <= width:
                rows[-1] += ' ' + w
            else:
                rows.append(w)
        if len(rows)*pts*1.24 <= height and all(f.getlength(r) <= width for r in rows):
            break
    for k, row in enumerate(rows):
        draw.text((x, y+(k-(len(rows)-1)/2)*pts*1.24), row, font=f, anchor='mm', fill=color)


def icon(d, x, y, kind, color, phase=0):
    """Illustrative symbols, never quantitative plots."""
    def point(deg, r):
        a = math.radians(deg)
        return x + math.cos(a)*r, y + math.sin(a)*r

    def dot(p, r, fill):
        a, b = p
        d.ellipse((a-r, b-r, a+r, b+r), fill)

    dot((x,y), 38, color)
    spin = 360*phase
    if kind == 'network':
        points = [point(i*72 + spin, 24) for i in range(5)]
        for p in points:
            d.line([p, (x,y)], INK, 3)
            dot(p, 5, INK)
        dot((x,y), 9, INK)
    elif kind == 'layers':
        for step in (1,0,-1):
            z = y+step*(12+4*math.sin(math.radians(spin)))
            d.polygon([(x-25,z),(x,z-12),(x+25,z),(x,z+12)], color, INK, 4)
    elif kind == 'contrast':
        box = (x-24,y-24,x+24,y+24)
        d.ellipse(box, outline=INK, width=4)
        d.pieslice(box, spin+90, spin+270, INK)
        dot(point(spin, 12), 5, INK)
        dot(point(spin+180, 12), 5, color)
    elif kind == 'measure':
        d.arc((x-25,y-20,x+25,y+30), 180, 360, INK, 5)
        d.line([(x,y+5),point(270+60*math.sin(math.radians(spin)), 18)], INK, 4)
        dot((x,y+5), 6, INK)
    elif kind == 'cycle':
        for i in range(3):
            a = spin+i*120
            d.arc((x-22,y-22,x+22,y+22), a+12, a+106, INK, 4)
            dot(point(a, 21), 6, INK)
    else:
        for r in (12,24):
            d.ellipse((x-r,y-r,x+r,y+r), outline=INK, width=3)
        dot(point(spin, 24), 6, INK)
        dot((x,y), 5, INK)


def positions(count, style):
    if style == 'sequence':
        return [(82+(i%2)*48, 526+(i-(count-1)/2)*min(154, 604/max(1,count-1))) for i in range(count)]
    if count <= 2:
        return [(360, 526+360*(i-(count-1)/2)) for i in range(count)]
    if count == 5:
        return [(360,266),(558,460),(515,750),(205,750),(162,460)]
    if count == 6:
        return [(360,268),(550,428),(550,640),(360,800),(170,640),(170,428)]
    return [(360+212*math.cos(math.tau*i/count-math.pi/2),
             532+267*math.sin(math.tau*i/count-math.pi/2)) for i in range(count)]


def board(plan, style, active=None):
    im = Image.new('RGB', (W, 966), INK)
    d = ImageDraw.Draw(im)
    for x in range(12, W, 24):
        for y in range(180, 910, 24):
            d.ellipse((x,y,x+2,y+2), '#285047')
    d.text((34,36), 'Strudy', fill=PAPER, font=font(29, 'georgiab'), anchor='lm')
    tag = 'KAVRAM HARİTASI' if style == 'orbit' else 'ANLATIM SIRASI'
    d.text((685,38), tag, font=font(19), fill=MINT, anchor='rm')
    centered(d, plan['title'], 360, 118, 640, 104, 42, PAPER, 'georgia')
    scenes = plan['scenes']
    points = positions(len(scenes), style)
    if style == 'orbit' and len(scenes)>1:
        for x,y in points:
            d.line([(360,532),(x,y)], '#8eae94', 3)
        for i in range(16):
            a = math.tau*i/16
            d.line([(360+r*math.cos(a),532+r*math.sin(a)) for r in (14,40)], MINT, 5)
        d.ellipse((349,521,371,543), AMBER)
    elif len(points)>1:
        d.line(points, '#8eae94', 5)
    for i, ((x,y), scene) in enumerate(zip(points,scenes)):
        c = PALETTE[i]
        background = c if i==active else PAPER
        if style == 'sequence':
            d.rounded_rectangle((x-52,y-52,678,y+52), 52, background)
            centered(d, scene['phrase'], (x+732)/2,y, 542-x,89,32,INK)
            d.text((627,y),f'{i+1:02}',font=font(20),fill=LEAF,anchor='mm')
        else:
            d.rounded_rectangle((x-135,y-49,x+135,y+84), 28, background)
            d.text((x-104,y-24),f'{i+1:02}',font=font(18),fill=LEAF,anchor='mm')
            centered(d, scene['phrase'], x,y+29,244,91,29,INK)
            y -= 55
        icon(d, x, y, scene['icon'], c if i!=active else PAPER)
    d.line((36,915,684,915), '#618675', 2)
    return im


def timestamp(t):
    return f'{int(t)//60:02}:{int(t)%60:02}'


def poster(path, plan, style, part):
    im = board(plan,style)
    draw = ImageDraw.Draw(im)
    draw.text((36,938), 'SES  /  '+timestamp(part['start'])+' — '+timestamp(part['end']),
              font=font(18), fill=PAPER, anchor='lm')
    draw.text((684,938), f"{len(plan['scenes'])} KAVRAM", font=font(18), fill=MINT, anchor='rm')
    tmp = path.with_suffix('.tmp')
    im.save(tmp, format='PNG')
    os.replace(tmp,path)


def captions(line):
    words = line['text'].split()
    f = font(33)
    rows = [[]]
    width = 0
    for i, w in enumerate(words):
        length = f.getlength(w)
        if width+length>630 and rows[-1]:
            rows.append([])
            width = 0
        rows[-1].append((i,w))
        width += length+10
    times = [t if t is not None else line['start']+(line['end']-line['start'])*i/len(words)
             for i,t in enumerate(line['times'])]
    return times, rows


def frames(plan, style, part, seconds):
    starts = [x['start'] for x in part['lines']]
    points = positions(len(starts),style)
    active = -1
    for tick in range(math.ceil(seconds*FPS)):
        t = part['start']+tick/FPS
        if active+1 < len(starts) and starts[active+1]<=t:
            active += 1
            scene = plan['scenes'][active]
            base = Image.new('RGB', (W,H), INK)
            base.paste(board(plan,style,active))
            draw = ImageDraw.Draw(base)
            draw.rounded_rectangle((20,937,700,1250), 34, PAPER)
            draw.text((55,978),f'KAVRAM   {active+1:02} / {len(starts):02}',anchor='lm',font=font(21),fill=LEAF)
            times, rows = captions(part['lines'][active])
            word = -1
            x,y = points[active]
            if style=='orbit':
                y -= 55
        current = max((i for i,s in enumerate(times) if s<=t),default=0)
        if current!=word:
            word = current
            page = next(i//4 for i,r in enumerate(rows) if r[-1][0]>=word)
            subset = rows[4*page:4*page+4]
            image = base.copy()
            draw = ImageDraw.Draw(image)
            for j,row in enumerate(subset):
                left, top = 55, 1115+(j-(len(subset)-1)/2)*50
                for idx,w in row:
                    size = font(33)
                    length = size.getlength(w)
                    if length>610:
                        size = font(int(33*610/length))
                        length = size.getlength(w)
                    if idx==word:
                        draw.rounded_rectangle((left-4,top-21,left+length+4,top+24), 7, MINT)
                    draw.text((left,top), w, fill=INK, font=size, anchor='lm')
                    left += length+10
        frame = image.copy()
        draw = ImageDraw.Draw(frame)
        icon(draw,x,y,scene['icon'],PAPER,((t-starts[active])/5)%1)
        draw.text((658,978), timestamp(t-part['start'])+' / '+timestamp(seconds),
                  anchor='rm', font=font(21), fill=LEAF)
        draw.rectangle((0,H-9,W*tick/max(1,math.ceil(seconds*FPS)-1),H), MINT)
        yield frame


def movie(path, plan, style, part, audio):
    seconds = part['end']-part['start']
    tmp = path.with_suffix('.tmp.mp4')
    cmd = [ffmpeg(),'-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}',
           '-r',str(FPS),'-i','pipe:0','-ss',str(part['start']),'-t',str(seconds),'-i',str(audio),
           '-map','0:v:0','-map','1:a:0','-c:v','libx264','-threads','4','-preset','veryfast',
           '-pix_fmt','yuv420p','-crf','18','-c:a','aac','-b:a','128k','-movflags','+faststart',str(tmp)]
    try:
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                for frame in frames(plan,style,part,seconds):
                    proc.stdin.write(frame.tobytes())
            finally:
                proc.stdin.close()
            if proc.wait(timeout=30):
                raise RuntimeError('encoder')
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)
