#!/usr/bin/env python3
"""用沒看過的音檔驗證「放寬危險事件」。方案在看到驗證分數之前就寫死，每案只改一個因素。
成立條件：召回率增加至少 0.15，且一般家庭聲音的新增誤報不超過 5%。
用法：validate_relax.py results/validation_scores.npz [results/t3_scores.npz]"""
import sys
from collections import Counter, deque
import numpy as np
from ablation import label, wilson
#          事件: [(名稱, 類別, 門檻, 需達標數 k, 觀察視窗 n), ...]；第一個是現行規則
CASES = {
    "scream": [("現行 2 連續", [11], .4, 2, 2), ("H1 改 1 個視窗", [11], .4, 1, 1), ("H1b 門檻 0.30", [11], .3, 2, 2)],
    "glass_break": [("現行 0.30", [437], .3, 1, 1), ("H4 門檻 0.20", [437], .2, 1, 1)],
    "smoke_alarm": [("現行 3 連續", [393, 394], .3, 3, 3), ("H2 8 個中 3 個", [393, 394], .3, 3, 8), ("H2b 門檻 0.20", [393, 394], .2, 3, 3)],
}
def fire(s, cls, th, k, n):
    q = deque(maxlen=n)
    for x in s[:, cls].max(1):
        q.append(x >= th)
        if sum(q) >= k: return True
    return False
def main(path, t3=None):
    d = np.load(path); clips = {k: d[k] for k in d.files if "|" not in k}
    N = Counter(map(label, clips))
    print("| 事件 | 方案 | 召回率（95% CI） | 其他聲音誤報 | 來源 |\n|---|---|---|---|---|")
    for ev, cases in CASES.items():
        neg = [k for k in clips if label(k) != ev]
        for name, *r in cases:
            tp = sum(fire(clips[k], *r) for k in clips if label(k) == ev)
            fp = Counter(label(k) for k in neg if fire(clips[k], *r))
            rec = "無新音檔" if not N[ev] else "%d/%d = %.2f（%.2f–%.2f）" % (tp, N[ev], tp / N[ev], *wilson(tp, N[ev]))
            print(f"| {ev} | {name} | {rec} | {sum(fp.values())}/{len(neg)} | {dict(fp) or '無'} |")
    if t3:
        d = np.load(t3); print("\n合成 T3 節奏（只檢查機制，不是召回率）\n\n| 音檔 | 達標序列（門檻 0.30） | 現行 | H2 | H2b |\n|---|---|---|---|---|")
        for k in sorted(x for x in d.files if "|" not in x):
            g = d[k][:, [393, 394]].max(1)
            print(f"| {k} | `{''.join('1' if x >= .3 else '.' for x in g)}` | " + " | ".join("觸發" if fire(d[k], *r) else "漏" for _, *r in CASES["smoke_alarm"]) + " |")
if __name__ == "__main__": main(*sys.argv[1:])
