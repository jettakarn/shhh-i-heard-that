#!/usr/bin/env python3
"""消融實驗與錯誤分析：ablation.py results/scores.npz
所有組別使用同一份模型分數，每一步只改一個因素。"""
import csv, dataclasses, sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np
HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "main"))
from legacy_engine import EVENTS, Engine
import engine as current

NAMES = [r["display_name"] for r in csv.DictReader(open(HERE.parent / "main/models/yamnet_class_map.csv"))]
KEYS = [e.key for e in EVENTS]
ONCE = {1: 1e9, 2: 1e9, 3: 1e9}

def load(path):
    d = np.load(path); return {k: d[k] for k in d.files if "|" not in k}, d
label = lambda k: k.rsplit("_", 1)[0]
def variant(**per_key):
    return tuple(dataclasses.replace(e, **per_key.get("all", {}), **per_key.get(e.key, {})) for e in EVENTS)
def rule(events):
    def f(s):
        eng = Engine(events, ONCE); return {a.event.key for t, w in enumerate(s) for a in eng.update(w, t * .5)}
    return f
def top1(s):  # 基準：不設門檻，任一視窗的第一名就是答案
    return {e.key for w in s for e in EVENTS if int(np.argmax(w)) in e.classes}
def wilson(k, n, z=1.96):
    p = k / n; c = (p + z*z/2/n) / (1 + z*z/n); h = z*np.sqrt(p*(1-p)/n + z*z/4/n/n) / (1 + z*z/n); return c-h, c+h
def evaluate(clips, f):
    n, hit = Counter(), defaultdict(Counter)
    for k, s in clips.items(): n[label(k)] += 1; hit[label(k)].update(f(s))
    return n, hit
def summary(n, hit):
    tp = {k: hit[k][k] for k in KEYS}
    fp = {k: sum(hit[l][k] for l in n if l != k) for k in KEYS}
    return tp, fp

NOEX = {"siren": {"exclude": {}, "threshold": .40}}
NO_SIREN = tuple(e for e in variant() if e.key != "siren")
STAGES = {
    "A0 模型第一名（無門檻）": top1,
    "A1 ＋規格門檻": rule(variant(all={"windows": 1}, **NOEX)),
    "A2 ＋連續視窗": rule(variant(**NOEX)),
    "A3 ＋警笛門檻 0.40→0.30": rule(variant(siren={"exclude": {}, "threshold": .30})),
    "A4 ＋排除警車": rule(variant(siren={"threshold": .30})),
    "A5 移除警笛": rule(NO_SIREN),
    "A6 ＋尖叫只需 1 個視窗（H1）": rule(tuple(dataclasses.replace(e, windows=1) if e.key == "scream" else e for e in NO_SIREN)),
    "A7 ＋煙霧 8 個中 3 個（H2，現行）": lambda s: {a.event.key for eng in [current.Engine(cooldown=ONCE)]
                                 for t, w in enumerate(s) for a in eng.update(w, t * .5)},
}
if __name__ == "__main__":
    clips, raw = load(sys.argv[1])
    print("## 消融\n\n| 組別 | " + " | ".join(e.name for e in EVENTS) + " | 平均召回率（不含警笛） | 誤報合計 | 警車/救護→警笛 | 講話/電視誤報 |\n|" + "---|" * (len(KEYS) + 5))
    for name, f in STAGES.items():
        n, hit = evaluate(clips, f); tp, fp = summary(n, hit)
        print(f"| {name} | " + " | ".join(f"{tp[k]}/{n[k]}" for k in KEYS) + f" | {np.mean([tp[k]/n[k] for k in KEYS if k != "siren"]):.2f} | {sum(fp.values())} | "
              f"{hit['police']['siren']+hit['ambulance']['siren']}/40 | {sum(hit['speech'].values())+sum(hit['tv'].values())}/40 |")
    print("\n## 現行系統（A7），95% Wilson 信賴區間\n\n| 事件 | 召回率 | 95% CI | 精確率 | 誤報來源 |\n|---|---|---|---|---|")
    for e in current.EVENTS:
        k = e.key; lo, hi = wilson(tp[k], n[k]); src = {l: hit[l][k] for l in n if l != k and hit[l][k]}
        print(f"| {e.name} | {tp[k]}/{n[k]} = {tp[k]/n[k]:.2f} | {lo:.2f}–{hi:.2f} | {tp[k]}/{tp[k]+fp[k]} = {tp[k]/max(tp[k]+fp[k],1):.2f} | {src or '無'} |")
    print("\n## 漏報原因（A7）\n\n| 事件 | 漏報 | 從未達門檻 | 達門檻但視窗數不足 | 漏報時最常見的模型判斷 |\n|---|---|---|---|---|")
    detail = []
    titles = {r["file"][:-4]: r["title"] for r in csv.DictReader(open(HERE / "audio/sources.csv"))}
    for e in current.EVENTS:
        why, tops = Counter(), Counter()
        for k, s in clips.items():
            if label(k) != e.key or e.key in STAGES["A7 ＋煙霧 8 個中 3 個（H2，現行）"](s): continue
            g = s[:, list(e.classes)].max(1); ok = g >= e.threshold
            r = "run" if ok.any() else "never"; why[r] += 1
            db = raw[k + "|db"]; act = np.argsort(db)[-4:]; m = s[act].max(0); m2 = m.copy(); m2[494] = 0
            top = [NAMES[i] for i in np.argsort(m2)[::-1][:3]]; tops.update(top[:1])
            detail.append((e.name, k, f"{g.max():.2f}", r, " / ".join(f"{t} {m2[NAMES.index(t)]:.2f}" for t in top), titles[k]))
        print(f"| {e.name} | {sum(why.values())} | {why['never']} | {why['run']} | {', '.join(f'{a}×{b}' for a, b in tops.most_common(4))} |")
    with open(HERE / "results/missed_clips.csv", "w", newline="") as fo:
        w = csv.writer(fo); w.writerow(["event", "clip", "best_target_score", "reason", "top3_when_loudest", "title"]); w.writerows(detail)
