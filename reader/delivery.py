"""Auditable alternatives for Kokoro. The PDF quote and the reading edition stay intact."""
import re

from textprep import spoken_form

MONTHS = "January February March April May June July August September October November December".split()
STYLES = ("clear", "explicit", "articulated")

# Explicit stress and vowel sounds for technical terminology. Phoneme hints
# go to Kokoro alone. They are never used in the ASR comparison.
PHONES = {"parameter": "pəɹˈæmᵻɾɚ", "parameters": "pəɹˈæmᵻɾɚz",
          "integer": "ˈɪntɪʤəɹ", "quantization": "kwˌɑntɪzˈAʃən",
          "Wikipedia": "wˌɪkɪpˈidiə", "pretrained": "pɹˌitɹˈAnd"}


def articulate(text):
    return re.sub(r"\b(?:"+"|".join(PHONES)+r")\b", lambda m: f"[{m[0]}](/{PHONES[m[0]]}/)", text)


def supported(item, paras):
    """Recover broken phrases only with matching text elsewhere in this document."""
    i = item["src"]
    words = item.get("wording", item["text"])
    nearby = range(max(0, i-8), min(len(paras), i+9))
    # A split worked example and the parallel English version, including both operands.
    match = re.fullmatch(r"Tennisbällen macht (\d+) Tennisbälle\.", words)
    if match and i:
        start = re.search(r"(\d+) Dosen von jeweils (\d+)$", paras[i-1]["text"])
        if start and int(start[1])*int(start[2]) == int(match[1]):
            phrase = f"{start[1]} cans of {start[2]} tennis balls each is {match[1]} tennis balls."
            for j in nearby:
                if phrase in paras[j]["text"]:
                    return dict(kind="parallel", refs=[i-1, j], operands=list(start.groups()))
    # Restore a hyphenated word across intervening plot ticks, preserving the labels.
    if re.match(r"Temperature \(a\) ChatGPT \(b\) GPT-\d+ ment in accuracy,", words):
        for j in range(i-1, max(-1, i-9), -1):
            prev = paras[j]["text"].strip()
            if prev == "Despite the large improve-":
                return dict(kind="continuation", refs=[j])
            if not re.fullmatch(r"[-_0-9. ]+", prev):
                break
    # OCR sometimes inserts fragments in the middle of "relation". Require
    # its exact following clause to recur intact in another source paragraph.
    match = re.search(r"\brelati [a-z]{1,6} [a-z]{1,6} [a-z]*on (between(?: [A-Za-z]+){5,7})\b", words)
    if match:
        for j, p in enumerate(paras):
            if i != j and "relation "+match[1] in p["text"]:
                return dict(kind="restored", refs=[j])
    return None


def render(parts, words, delivery):
    style = delivery["style"]
    if style not in STYLES:
        raise ValueError("Bilinmeyen seslendirme biçimi")
    explicit = style != "clear"
    evidence = delivery.get("support", {})
    kind = evidence.get("kind")
    if kind == "parallel":
        a, b = map(spoken_form, evidence["operands"])
        parts[:] = [f"{a} cans of {b} tennis balls each", "make", parts[2], "tennis balls."]
    elif kind == "continuation":
        parts[:6] = ["Temperature.", "Panel A,", "Chat G P T.", "Panel B,",
                     parts[4]+".", "Despite the large improvement"]
    elif kind == "restored":
        j = words.index("relati")
        parts[j:j+4] = ["relation", "", "", ""]
    for i, word in enumerate(words):
        after = words[i+1] if i+1 < len(words) else ""
        bare = word.rstrip(".,!?:;)")
        tail = word[len(bare):]
        if bare == "System" and re.fullmatch(r"\d+['’]s", after) and words[i+2:i+3] == ["operations"]:
            parts[i:i+3] = ["The operations of", "System number", spoken_form(after[:-2])]
        elif re.search(r"\bSystem$", bare) and re.fullmatch(r"\d+[.,;:)]?", after):
            parts[i] += " number"
        elif bare in ("Table", "Figure") and re.fullmatch(r"\d+[.,;:)]?", after):
            parts[i] += " number"
        elif re.fullmatch(r"GPT-\d+['’]s", bare) and after == "confidence":
            parts[i:i+2] = ["the confidence of", "G P T "+spoken_form(bare[4:-2])]
        elif bare == "TPU" and re.fullmatch(r"v\d+['’]s", after) and words[i+2:i+6] == [
                "larger", "high-speed", "interconnect", "domains."]:
            parts[i:i+6] = ["the larger", "high-speed", "interconnect", "domains of", "T P U",
                            "version "+spoken_form(after[1:-2])+"."]
        elif re.fullmatch(r"\d+¢", bare):
            parts[i] = spoken_form(bare[:-1])+(" cent" if bare == "1¢" else " cents")+tail
        elif re.fullmatch(r"[a-z]{3,}\.\d{1,2}", bare) and after[:1].isupper():
            noun, number = bare.split(".")
            parts[i] = f"{noun}. Footnote number {spoken_form(number)}."
        elif i and words[i-1].lstrip("(") in MONTHS and re.fullmatch(r"20\d\d", bare):
            parts[i] = "of "+spoken_form(f"{int(bare):,}")+tail
        elif bare == "int8":
            parts[i] = "eight bit integer"+tail
        elif bare == "over-fitting":
            parts[i] = "overfitting"+tail
        elif bare == "sharded-over-heads":
            parts[i] = "sharded across heads"+tail
        elif bare == "DrQA":
            parts[i] = ("D R, Q A," if style == "articulated" else "D R Q A")+tail
        elif bare == "*-random":
            parts[i] = "star random"+tail
        elif bare == "checkpoint" and explicit and i and words[i-1] in ("pretrained", "model"):
            parts[i] = ("state saved during training" if i and words[i-1] == "model" else "model snapshot")+tail
        elif bare == "overweighting" and explicit:
            parts[i] = "excessive weighting"+tail
        elif bare == "overweighted" and after == "nonetheless." and explicit:
            parts[i:i+2] = ["still assigned", "excessive weight."]
        elif bare == "willpower" and explicit:
            parts[i] = "strength of will"+tail
        elif bare == "weekdays" and explicit:
            parts[i] = "days of the working week"+tail
        if explicit:
            parts[i] = re.sub(r"\bmilliseconds\b", "thousandths of a second", parts[i])
    return parts
