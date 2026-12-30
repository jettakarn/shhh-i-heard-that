#!/usr/bin/env python3
"""驗證集：放寬規則的假設只能用這批沒看過的音檔評分。用法同 prepare_audio.py。
挑選只看標題與標籤；已在 audio/sources.csv 用過的一律排除。"""
from audio_tools import *
from collections import Counter
used = {r["title"] for r in csv.DictReader(open(Path(__file__).parent / "audio/sources.csv"))}
used |= {t for x in list(used) for t in x.split(" + ")}
DANGER = {"Screaming", "Shatter", "Glass", "Explosion", "Alarm", "Shout", "Yell"}
def pick(want, n=40, title="", ban=DANGER):
    c = fsd(lambda t, s, l: want in l and not (l - {want}) & ban and re.search(title, t), 10**6)
    return [x for x in c if x[2] not in used][:n]
sets = {
    "scream": pick("Screaming", title="scream", ban={"Laughter", "Explosion"}),
    "glass_break": pick("Shatter", title="glass|break|shatter|smash|window|bottle", ban={"Explosion"}),
    "speech": pick("Speech"), "kids": pick("Child_speech_and_kid_speaking"), "laughter": pick("Laughter"),
    "crying": pick("Crying_and_sobbing"), "music": pick("Music"), "dishes": pick("Dishes_and_pots_and_pans"),
    "door": pick("Door"), "phone": pick("Telephone", ban={"Speech"}),
    "clock_alarm": [(f"{ESC}/{r['filename']}", "ESC-50", r["filename"], "CC BY-NC") for r in csv.DictReader(open(META / "esc50.csv")) if r["category"] == "clock_alarm"],
}
jobs = [(l, i, s) for l, ss in sets.items() for i, s in enumerate(ss)]
with ThreadPoolExecutor(8) as ex: rows = [r for r in ex.map(build, jobs) if r]
import hashlib, shutil
seen, keep = set(), []
for r in rows:
    h = hashlib.sha256((OUT / r[0]).read_bytes()).digest()
    if h in seen: (OUT / r[0]).unlink()
    else: seen.add(h); keep.append(r)
with open(OUT / "sources.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["file", "label", "url", "source", "title", "license"]); w.writerows(keep)
shutil.rmtree(RAW)
print(dict(Counter(r[1] for r in keep)))
