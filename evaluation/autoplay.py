#!/usr/bin/env python3
"""自動播放音檔並記錄每次播放的時間（Pi 時鐘），格式與 measure.py 的 trials.csv 相同。

  autoplay.py --offset 秒 --per-class 1 --out check.csv     試播
  autoplay.py --offset 秒 --per-class 20 --out trials.csv   正式量測
音檔不足 20 個的類別會重複使用。順序隨機打散，同類不相鄰，避免冷卻互相影響。
"""
import argparse, csv, random, subprocess, time, wave
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path

AUDIO = Path(__file__).parent / "audio"
GAP = 2.2  # 聲音結束到下一個開始；要大於模型視窗 0.975 秒加 measure.py 的 1 秒寬限

ap = argparse.ArgumentParser()
ap.add_argument("--offset", type=float, required=True, help="Pi 時鐘減本機時鐘（秒）")
ap.add_argument("--per-class", type=int, default=20)
ap.add_argument("--labels", nargs="*")
ap.add_argument("--out", required=True)
ap.add_argument("--dry-run", action="store_true")
a = ap.parse_args()

clips = defaultdict(list)
for p in sorted(AUDIO.glob("*.wav")):
    clips[p.stem.rsplit("_", 1)[0]].append(p)
labels = a.labels or sorted(clips)
rng, order = random.Random(7), []
queues = {l: [clips[l][i % len(clips[l])] for i in range(a.per_class)] for l in labels}
for i in range(a.per_class):  # 每輪各類一次，輪內隨機
    round_ = rng.sample(labels, len(labels))
    if order and len(labels) > 1 and round_[0] == order[-1][0]:
        round_.append(round_.pop(0))
    order += [(l, queues[l][i]) for l in round_]

def seconds(p):
    with wave.open(str(p)) as w: return w.getnframes() / w.getframerate()

total = sum(seconds(p) + GAP for _, p in order)
print(f"{len(order)} 次播放，約 {total / 60:.0f} 分鐘", {l: len(set(queues[l])) for l in labels}, flush=True)
if a.dry_run: raise SystemExit
shift = timedelta(seconds=a.offset)
with open(a.out, "x", newline="") as f:
    w = csv.writer(f); w.writerow(["start", "end", "label", "file"])
    for n, (label, p) in enumerate(order, 1):
        t = datetime.now() + shift
        subprocess.run(["paplay", str(p)], check=True)
        w.writerow([t.isoformat(), (datetime.now() + shift).isoformat(), label, p.name]); f.flush()
        print(f"{n}/{len(order)} {p.name}", flush=True)
        time.sleep(GAP)
