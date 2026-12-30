#!/usr/bin/env python3
"""量測精確率與召回率。

先在另一個終端機執行：
  python monitor.py --no-push --config config.measure.toml --events measure_events.csv
再對每類事件與干擾聲各跑一次：
  python measure.py trial smoke_alarm      （干擾聲用 speech、tv、police、ambulance）
最後：
  python measure.py report
"""
import argparse
import csv
import time
from datetime import datetime, timedelta

from engine import EVENTS

NAMES = {e.key: e.name for e in EVENTS}
NOISE = ("speech", "tv", "police", "ambulance")


def read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def trial(a):
    for i in range(1, a.count + 1):
        input(f"[{a.label} {i}/{a.count}] 按 Enter 後立刻播放聲音…")
        start = datetime.now()
        time.sleep(a.window)
        with open(a.trials, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if f.tell() == 0:
                w.writerow(["start", "end", "label"])
            w.writerow([start.isoformat(), datetime.now().isoformat(), a.label])
        print("  已記錄，請等聲音停止再開始下一次")


def score(trials, events):
    """每次播放內，同一事件不論觸發幾次都只算一次。"""
    stats = {k: {"tp": 0, "fp": 0, "fn": 0} for k in NAMES}
    for t in trials:
        lo = datetime.fromisoformat(t["start"])
        hi = datetime.fromisoformat(t["end"]) + timedelta(seconds=1)
        seen = {e["event"] for e in events
                if lo <= datetime.fromisoformat(e["time"]) <= hi}
        for key, name in NAMES.items():
            if t["label"] == key:
                stats[key]["tp" if name in seen else "fn"] += 1
            elif name in seen:
                stats[key]["fp"] += 1
    return stats


def report(a):
    trials = read(a.trials)
    noise = sum(t["label"] in NOISE for t in trials)
    print(f"共 {len(trials)} 次播放，其中干擾聲 {noise} 次\n")
    print("| 事件 | 播放 | TP | FN | FP | 精確率 | 召回率 |")
    print("|---|---|---|---|---|---|---|")
    for key, s in score(trials, read(a.events)).items():
        tp, fp, fn = s["tp"], s["fp"], s["fn"]
        p = f"{tp / (tp + fp):.2f}" if tp + fp else "無"
        r = f"{tp / (tp + fn):.2f}" if tp + fn else "未測"
        print(f"| {NAMES[key]} | {tp + fn} | {tp} | {fn} | {fp} | {p} | {r} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--trials", default="trials.csv")
    sub = ap.add_subparsers(required=True)
    t = sub.add_parser("trial")
    t.add_argument("label", choices=[*NAMES, *NOISE])
    t.add_argument("--count", type=int, default=20)
    t.add_argument("--window", type=float, default=10, help="每次觀察秒數")
    t.set_defaults(func=trial)
    r = sub.add_parser("report")
    r.add_argument("--events", default="measure_events.csv")
    r.set_defaults(func=report)
    a = ap.parse_args()
    a.func(a)


if __name__ == "__main__":
    main()
