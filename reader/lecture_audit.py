"""Measure adjacent paragraph and chapter changes before and after Turkish pacing."""

import argparse
from pathlib import Path
import numpy as np
import soundfile as sf
from common import read_json, write_json
from lecture_pacing import pitch, syllables
from narrative_video import render_inputs


def stats(values):
    if not values:
        return None
    return dict(
        zip(
            ('p10', 'median', 'p90', 'max'), map(float, np.round(np.percentile(values, [10, 50, 90, 100]), 3))
        )
    )


def summarize(rows, stage):
    voiced = [row[stage] for row in rows if row[stage]['hz']]
    pairs = [(a, b) for a, b in zip(rows, rows[1:]) if a[stage]['hz'] and b[stage]['hz']]

    def delta(a, b):
        return abs(12 * np.log2(b[stage]['hz'] / a[stage]['hz']))

    return dict(
        hz=stats([r['hz'] for r in voiced]),
        syllablesPerSecond=stats([r[stage]['speed'] for r in rows]),
        paragraphSemitones=stats([delta(a, b) for a, b in pairs]),
        chapterSemitones=stats([delta(a, b) for a, b in pairs if a['section'] != b['section']]),
        db=stats([r['db'] for r in voiced]),
    )


def measure(x, rate, text):
    return dict(
        hz=round(pitch(x, rate), 2),
        speed=round(syllables(text) * rate / len(x), 3),
        db=round(float(20 * np.log10(max(np.std(x), 1e-9))), 2),
    )


def audit(work):
    outline = read_json(work / 'outline.json')
    if outline.get('language', 'tr') != 'tr':
        raise ValueError('Turkish narration required')
    rows = []
    for i in range(len(read_json(work / 'parts.json'))):
        stem, _, plan, paths, _, _ = render_inputs(work, i, work / 'render')
        data = read_json(stem.with_suffix('.json'))
        with sf.SoundFile(stem.with_suffix('.wav')) as stream:
            rate = stream.samplerate
            for j, (p, row) in enumerate(zip(plan, data['rows'], strict=True)):
                text = p['speech']
                x, r = sf.read(paths[j], dtype='float32')
                stream.seek(round(row['start'] * rate))
                y = stream.read(round((row['end'] - row['start']) * rate), dtype='float32')
                identical = r == rate and np.array_equal(x, y)
                if outline.get('narrator', 'v0') == 'v0' and not identical:
                    raise ValueError(f'Raw voice mismatch {i}/{j}')
                raw = measure(x, r, text)
                rows.append(
                    dict(
                        section=i,
                        index=j,
                        identical=identical,
                        raw=raw,
                        paced=raw if identical else measure(y, rate, text),
                    )
                )
    return dict(raw=summarize(rows, 'raw'), paced=summarize(rows, 'paced'), rows=rows)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('work', type=Path)
    args = parser.parse_args()
    report = audit(args.work)
    write_json(args.work / 'voice-audit.json', report, indent=2)
    print(report['raw'], report['paced'])
