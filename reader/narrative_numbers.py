"""Ground quantitative narration in the supplied literals before Turkish pronunciation."""

import re

ONES = 'sıfır bir iki üç dört beş altı yedi sekiz dokuz'.split()
TENS = 'sıfır on yirmi otuz kırk elli altmış yetmiş seksen doksan'.split()
MAGNITUDES = ['', 'bin', 'milyon', 'milyar', 'trilyon', 'katrilyon']


def integer(value):
    if not value:
        return ONES[0]
    groups = []
    for i, unit in enumerate(MAGNITUDES):
        value, group = divmod(value, 1000)
        if not group:
            continue
        h, t = divmod(group, 100)
        t, o = divmod(t, 10)
        words = []
        if h:
            if h > 1:
                words.append(ONES[h])
            words.append('yüz')
        if t:
            words.append(TENS[t])
        if o and not (i == 1 and group == 1):
            words.append(ONES[o])
        if unit:
            words.append(unit)
        groups.insert(0, ' '.join(words))
    if value:
        raise ValueError('Sayı aralık dışında')
    return ' '.join(groups)


def decimal(token):
    a, mark, b = token.partition('.')
    words = integer(int(a))
    if mark:
        zeros = len(b) - len(b.lstrip('0'))
        frac = ['sıfır'] * zeros
        if b.lstrip('0'):
            frac.append(integer(int(b)))
        words += ' virgül ' + ' '.join(frac)
    return words


def spoken(text):
    text = re.sub(r'\b[1-9]\d{0,2}(?:,\d{3})+\b', lambda m: m[0].replace(',', ''), text)
    text = re.sub(r'(\d),(?=\d)', r'\1.', text)
    text = re.sub(r'10\s*\^\s*([−-]?)', lambda m: 'on üzeri ' + ('eksi ' if m[1] else ''), text)
    text = re.sub(r'\b(\d+)K\b', r'\1 bin', text)
    text = re.sub(r'\b(\d+)M\b', r'\1 milyon', text)
    text = re.sub(r'\d+(?:\.\d+)?', lambda m: ' ' + decimal(m[0]) + ' ', text)
    for word, sound in {
        'BLEU': 'blu',
        'WMT': 've me te',
        'GPU': 'ci pi yu',
        'FLOPs': 'flops',
        'WSJ': 'vol strit cörnıl',
        'TFLOPS': 'teraflops',
        'RNN': 'ar en en',
        'LSTM': 'el es ti em',
        'PPL': 'perpleksite',
    }.items():
        text = re.sub(r'\b' + word + r'\b', sound, text)
    text = re.sub(r"\s+([.,!?'])", r'\1', text)
    return ' '.join(text.split())


def figures(text):
    text = re.sub(r'\[[\d, ]+\]', '', text)
    text = re.sub(r'\b[1-9]\d{0,2}(?:,\d{3})+\b', lambda m: m[0].replace(',', ''), text)
    return set(re.findall(r'\d+(?:\.\d+)?', text))
