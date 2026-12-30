#!/usr/bin/env python3
"""H0 家庭誤報率：h0_report.py <monitor 的 log> <events.csv> [--real 真實事件數]
監聽時數以完成的推論次數計算（每次 0.5 秒），中途停機不算。"""
import argparse, csv, math
from collections import Counter

ap = argparse.ArgumentParser()
ap.add_argument("log"); ap.add_argument("events"); ap.add_argument("--real", type=int, default=0)
a = ap.parse_args()
windows = sum(" dBFS" in l for l in open(a.log, encoding="utf-8", errors="replace"))
try: rows = list(csv.DictReader(open(a.events, encoding="utf-8")))
except FileNotFoundError: rows = []
days = windows * .5 / 86400
k = len(rows) - a.real

def upper(k, conf=.95):
    """Poisson 平均數的單尾信賴上限（二分搜尋）。"""
    lo, hi = 0.0, 10.0 + 5 * k
    for _ in range(80):
        m = (lo + hi) / 2
        p = sum(math.exp(-m) * m**i / math.factorial(i) for i in range(k + 1))
        lo, hi = (m, hi) if p > 1 - conf else (lo, m)
    return hi

print(f"監聽 {days * 24:.1f} 小時，觸發 {len(rows)} 次，其中真實事件 {a.real} 次，誤報 {k} 次")
for (lv, ev), n in Counter((r["level"], r["event"]) for r in rows).most_common(): print(f"  {lv} {ev}: {n}")
for r in rows: print("  ", r["time"][:19], r["level"], r["event"], r["score"])
if days > 0: print(f"誤報率 {k / days:.2f} 次/天；95% 信心上限 {upper(k) / days:.1f} 次/天")
