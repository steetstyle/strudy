"""Text layer in reading order, excluding the bibliography."""

import re


def pages(pdf):
    import pypdfium2

    with pypdfium2.PdfDocument(pdf) as doc:
        bibliography = False
        for i in range(len(doc)):
            page = doc[i]
            raw = page.get_textpage().get_text_bounded().replace('\r', '')
            page.close()
            raw = re.sub(r'\n\d+\s*$', '', raw)
            if i == 0 and '\nAbstract\n' in raw:
                raw = raw.split('\nAbstract\n', 1)[1]
            if bibliography and re.search(
                r'(?im)^(appendix|ekler|attention visualizations|figure \d+:)', raw
            ):
                bibliography = False
            if bibliography:
                continue
            match = re.search(r'(?im)^(references|bibliography|kaynakça)\s*$', raw)
            if match:
                raw = raw[: match.start()]
                bibliography = True
            text = re.sub(r'(?<=\w)-\n(?=[a-z])', '', raw).strip()
            if text:
                yield i + 1, text


def chunks(text, target=1350):
    while len(text) > target:
        ends = [m.end() for m in re.finditer(r'[.!?]\s+|\n(?=\d+\.\d* [A-Z])', text[:target])]
        cut = ends[-1] if ends and ends[-1] > target // 3 else text.rfind('\n', 0, target)
        if cut < 1:
            cut = text.rfind(' ', 0, target)
        if cut < 1:
            cut = target
        yield text[:cut].strip()
        text = text[cut:].strip()
    if text:
        yield text
