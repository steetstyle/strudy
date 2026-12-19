"""Additional book-specific diagnostic. This file is never imported by production."""
import argparse
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import topics
from common import read_json

# Fixed diagnostic prompts across chapters outside the development questions.
PROBES={
    "ch02":("Dikkat yükü",r"pupil",r"effort|task|load"),
    "ch03":("Benlik tükenmesi",r"depletion",r"control|effort"),
    "ch05":("Bilişsel kolaylık",r"ease",r"truth|true|familiar"),
    "ch09":("Soru değiştirme",r"substitut",r"question"),
    "ch10":("Örneklem boyutu",r"small",r"sample",r"extreme|varia|chance"),
    "ch11":("Çıpalama",r"anchor",r"estimat|adjust"),
    "ch12":("Erişilebilirlik",r"availab",r"ease|recall|memory"),
    "ch14":("Taban oran",r"base.rate",r"representati|similar"),
    "ch15":("Birleşim yanılgısı",r"conjunction",r"fallacy|probab"),
    "ch17":("Ortalamaya dönüş",r"regression",r"correlation"),
    "ch19":("Geriye bakış",r"hindsight",r"outcome|bias"),
    "ch22":("Uzman sezgisi",r"regular|predictab",r"learn|feedback"),
    "ch23":("Dışarıdan bakış",r"outside view|reference class",r"forecast|predict|plan"),
    "ch26":("Kayıptan kaçınma",r"loss",r"gain",r"avers|loom|twice|strong"),
    "ch27":("Sahiplik etkisi",r"endowment",r"own|loss|sell"),
    "ch29":("Dört olasılık deseni",r"probabilit",r"gain|loss",r"risk|certainty"),
    "ch30":("Nadir olaylar",r"rare",r"overweight|overestimat"),
    "ch32":("Batık maliyet",r"sunk.cost",r"invest|decision|fallacy"),
    "ch35":("Anının sonu",r"peak",r"end",r"duration|memory|pain"),
    "ch38":("Odaklanma yanılgısı",r"focusing illusion",r"life|attention|happ"),
}


def check(root):
    passed=0
    for key,(name,*patterns) in PROBES.items():
        plan=read_json(root/key/"topics.json")
        for group in plan["groups"]:
            text=" ".join(s.get("wording",s["text"]) for s in group["items"])
            if all(re.search(pattern,text,re.I) for pattern in patterns):
                passed+=1
                break
        else:
            print(key,name,"· aynı pasajda eşleşmedi")
    print(passed,"/",len(PROBES),"konunun terimleri aynı pasajda bulundu.")


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("--root",type=Path,default=topics.ROOT)
    check(ap.parse_args().root)
