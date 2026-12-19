"""Speech-only normalization with the original word indices preserved."""
import re
from textprep import spoken_form

EXTRA_SPEEDS=(.90,.98,1.08,.96)
LETTERS={"dk":"D K","dv":"D V","dmodel":"D model","ReLU":"ray loo",
         "bfloat16":"B float sixteen","int8":"int eight","int16":"int sixteen",
         "GPUs":"G P Us","TPU":"T P U","MFU":"M F U","DrQA":"Doctor Q A",
         "WYSIATI":"wisee ah tee","zerovalidity":"zero validity","less-is-more":"less is more"}


def normalize(parts,words,comparison):
    for i,w in enumerate(words):
        token=w.strip('“”"(),.:;!?')
        before,_,after=w.partition(token) if token else ("","","")
        if comparison and w=="·":
            parts[i]=","
        elif comparison and token.startswith("¶") and token[1:].isdigit():
            parts[i]=before+"paragraph "+spoken_form(token[1:])+after
        elif token in LETTERS:
            parts[i]=before+LETTERS[token]+after
        elif w=="→":
            parts[i]="becomes"
        elif re.fullmatch(r"\d+(?:\.\d+)?ms/token[,.]?",w):
            parts[i]=spoken_form(w.split("ms")[0])+" milliseconds per token"+after
        elif token.upper().startswith("GPT-") and re.search(r"-\d{3}$",token) and i+1<len(words) and re.match(r"\d-preview",words[i+1]):
            base,version=token.rsplit("-",1)
            parts[i]=before+"G P T "+spoken_form(base[4:])+", "+" ".join(spoken_form(d) for d in version)
        elif i and re.match(r"\d-preview",token) and re.search(r"-\d{3}$",words[i-1]):
            parts[i]=spoken_form(token[0])+" preview"+after
        elif re.fullmatch(r"\d[bB]-(?:chat|base)",token) and i and re.search(r"-\d$",words[i-1]):
            base,digit=words[i-1].rsplit("-",1)
            parts[i-1]=spoken_form(base)
            parts[i]=spoken_form(digit+token[0])+" billion "+token.split("-")[-1]+after
    return parts
