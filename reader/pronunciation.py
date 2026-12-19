"""Give the local English Kokoro voice phoneme hints for Turkish examples.

Only synthesizer input has IPA. Captions, search, and the independent CTC
readback use the actual words from the source.
"""
import re

DISTINCT=re.compile("[ıİşŞğĞ]")
TR_WORD=re.compile(r"(?<![\w-])[A-Za-zıİöÖüÜçÇşŞğĞ]+(?:-[A-Za-zıİöÖüÜçÇşŞğĞ]+)*(?![\w-])")
VOWELS="aeıioöuü"
SOUNDS={"a":"ɑ","e":"ɛ","ı":"ɯ","i":"i","o":"ɔ","ö":"ø","u":"u","ü":"y",
        "ğ":"ː","c":"ʤ","ç":"ʧ","g":"ɡ","j":"ʒ","ş":"ʃ","r":"ɾ","y":"j"}


def turkish(word):
    bare=word.translate(str.maketrans("Iİ","ıi")).lower().replace("-","")
    phones=[SOUNDS.get(c,c) for c in bare]
    vowels=[i for i,c in enumerate(bare) if c in VOWELS]
    if len(vowels)>1:
        index=max(vowels[-2]+1,vowels[-1]-1)
        phones.insert(index,"ˈ")
    return "".join(phones)


def marked(text):
    if not DISTINCT.search(text):
        return text
    # If a word is explicitly decomposed into morphemes, pronounce all
    # components consistently, even those using only ASCII characters.
    parts=set()
    for m in re.finditer(r"([\w-]+) becomes ([\w-]+(?: plus [\w-]+)*)",text):
        if DISTINCT.search(m[0]):
            parts.update([m[1],*m[2].split(" plus ")])
    def hint(m):
        word=m[0]
        if not DISTINCT.search(word) and word not in parts and not re.search("[üöç]",word):
            return word
        if not any(c in VOWELS for c in word.lower()):
            return word
        return "["+word+"](/"+turkish(word)+"/)"
    return TR_WORD.sub(hint,text)
