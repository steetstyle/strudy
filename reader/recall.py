"""Build optional recall cues from the words a listener actually heard."""
import re
from collections import Counter
from evidence import STOP

IGNORE = STOP | set("""although however therefore another someone neither rather instead whether despite
themselves ourselves something anything several usually simply greater higher lower between average based
become already following without provide provides example particular examples results respectively being
addition because according except either little possible different analysis discussed including directly
report experiments authors compared particularly finally obtained similar suggest consider across during
through previous multiple proposed performance specific evidence significant important general various
always participants instance additional number both relatively response system systems method models
model studies demonstrate current question questions answers answer typically significantly approximately
largely clearly consequently nevertheless further especially experimental present experiments datasets
usually certain problem under likely research better worse common method studies simply against standard
need needed often tasks about would systems simultaneously although before still years think thing
actually usually being always above anything through individual differently people examples people
process humans compare appendix approach whereas before significantly otherwise language languages""".split())
TOKEN = re.compile(r"(?<![\w-])(?:\d+(?:[.,]\d+)*(?:%|ms|GB|B|×)?|[A-Za-z][\w-]{3,}|[A-Z]{2,3})(?![\w-])")


def prompts(groups,title):
    """Offsets refer to Python Unicode code points. Do not insert generated facts."""
    def keys(text):
        return [m[0].lower() for m in TOKEN.finditer(text)]
    freq=Counter(k for g in groups for s in g["items"] for k in keys(s["text"]))
    subject=set(keys(title))
    used=set()
    out=[]
    for g in groups:
        options=[]
        for j,s in enumerate(g["items"]):
            text=s["text"]
            counts=Counter(keys(text))
            for m in TOKEN.finditer(text):
                word=m[0].lower()
                if (not m.start() or len(text.split())<6 or word in IGNORE or word in used
                        or counts[word]>1 or m[0].endswith("-") or re.search(r"et al\. \($",text[:m.start()])):
                    continue
                numeric=word[0].isdigit()
                if numeric and (re.fullmatch(r"(19|20)\d\d",word) or text[m.start()-1] in "+−-"):
                    continue
                score=(3*numeric + 2*(word in subject) + 1.4*m[0].isupper()
                       + min(freq[word]-1,3)*.55 + min(len(word),14)*.08
                       + 1.2*word.endswith("%") - .025*max(0,len(text.split())-33)
                       - 2*word.endswith("ly") - 1.5*(len(word)<5 and not numeric and not m[0].isupper()))
                options.append((score,j,m.start(),m.end(),word))
        if not options:
            out.append(None)
            continue
        _,j,a,b,k=max(options,key=lambda x:x[0])
        out.append([j,a,b])
        used.add(k)
    return out
