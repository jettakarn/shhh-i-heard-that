#!/usr/bin/env python3
"""聲音到手機響鈴的完整延遲。手機放在本機旁邊並開啟通知音。

  latency.py <門鈴.wav> --trials 5 --gap 185 --out latency.csv
本機播放音效並同時用內建麥克風錄音，從同一段錄音找出「音效開始」與「手機響鈴開始」，
兩者相減，所以不受時鐘差影響。錄音只放在記憶體，算完即丟。gap 要大於 L1 冷卻 180 秒。"""
import argparse, csv, subprocess, time, wave
from datetime import datetime
import numpy as np

RATE = 48000
ap = argparse.ArgumentParser()
ap.add_argument("clip"); ap.add_argument("--trials", type=int, default=5)
ap.add_argument("--gap", type=float, default=185); ap.add_argument("--listen", type=float, default=12)
ap.add_argument("--clip-seconds", type=float, default=1.2); ap.add_argument("--out"); ap.add_argument("--verbose", action="store_true", help="印出每 0.25 秒的最大音量")
a = ap.parse_args()
with wave.open(a.clip) as w:
    x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
on = int(np.argmax(np.abs(x) > .05)); x = x[on:on + int(a.clip_seconds * RATE)].copy()
f = int(.02 * RATE); x[-f:] *= np.linspace(1, 0, f)
pcm = (x * 32767).astype(np.int16).tobytes()
FMT = ["--raw", "--format=s16le", f"--rate={RATE}", "--channels=1"]

def trial():
    rec = subprocess.Popen(["parecord", *FMT, "--latency-msec=20"], stdout=subprocess.PIPE)
    try:
        need, buf = int((1 + a.listen) * RATE) * 2, bytearray()
        while len(buf) < RATE * 2: buf += rec.stdout.read(4800)          # 先錄 1 秒背景
        t0 = time.time() - len(buf) / 2 / RATE                             # 錄音起點的本機時間
        play = subprocess.Popen(["paplay", *FMT, "--latency-msec=20"], stdin=subprocess.PIPE)
        play.stdin.write(pcm); play.stdin.close()
        while len(buf) < need: buf += rec.stdout.read(4800)
        play.wait()
    finally:
        rec.terminate(); rec.wait()
    y = np.frombuffer(bytes(buf), np.int16).astype(np.float32) / 32768
    y = np.diff(y, prepend=y[0])                                           # 去掉低頻隆隆聲
    n = 1 << int(np.ceil(np.log2(len(y) + len(x)))); d = np.diff(x, prepend=0)
    c = np.abs(np.fft.irfft(np.fft.rfft(y, n) * np.conj(np.fft.rfft(d, n)), n))[:len(y)]
    start = int(np.argmax(c)); sharp = c[start] / (np.median(c) + 1e-12)   # 互相關找音效開始
    h = RATE // 100; e = 10 * np.log10(np.mean(y[:len(y)//h*h].reshape(-1, h) ** 2, 1) + 1e-12)
    noise = np.median(e[20:90]); s = (start + len(x)) // h + 25            # 音效結束後 0.25 秒起找響鈴
    hot = e > noise + 12
    ring = next((i for i in range(s, len(e) - 8) if hot[i:i + 8].sum() >= 6), None)
    if a.verbose: print("   ", " ".join(f"{e[j:j+25].max():.0f}" for j in range(start//h, len(e) - 24, 25)))
    wall = lambda sec: datetime.fromtimestamp(t0 + sec).strftime("%H:%M:%S.%f")[:-4]
    print(f"    音效 {wall(start / RATE)}  響鈴 {wall(ring * .01) if ring is not None else chr(45)}（本機時間，可與 Pi 的推播紀錄對照）")
    return start / RATE, sharp, noise, e[start//h:start//h+50].max(), None if ring is None else ring * .01 - start / RATE, (None if ring is None else e[ring:ring+50].max())

rows = []
for k in range(a.trials):
    if k: time.sleep(max(0, a.gap - a.listen))
    t = datetime.now().isoformat(timespec="seconds"); st, sharp, noise, clip, lat, lev = trial()
    rows.append((k + 1, t, "" if lat is None else f"{lat:.2f}"))
    print(f"{k+1} {t} 音效於錄音 {st:.2f} 秒（清晰度 {sharp:.0f}）背景 {noise:.0f} dB 音效 {clip:.0f} dB → 響鈴", "未偵測到" if lat is None else f"{lat:.2f} 秒後（{lev:.0f} dB）", flush=True)
v = [float(r[2]) for r in rows if r[2]]
if v: print(f"成功 {len(v)}/{len(rows)}，中位數 {np.median(v):.2f} 秒，範圍 {min(v):.2f}–{max(v):.2f} 秒")
if a.out:
    with open(a.out, "x", newline="") as g: w = csv.writer(g); w.writerow(["trial", "time", "latency_s"]); w.writerows(rows)
