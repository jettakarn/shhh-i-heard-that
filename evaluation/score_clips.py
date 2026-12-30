#!/usr/bin/env python3
"""在 Pi 上執行：score_clips.py <音檔目錄> <shhh-i-heard-that 目錄> <輸出.npz>
把每段音檔送進正式系統的降頻與 YAMNet，存下每個 0.5 秒視窗的 521 類分數與音量。
之後的消融與錯誤分析都用同一份分數，不必重跑模型。"""
import sys, wave
from pathlib import Path
sys.path.insert(0, sys.argv[2])
import numpy as np
from audio import HOP_IN, NEED_IN, dbfs, to_model_input
from classifier import Classifier
c, out, ms = Classifier(), {}, []
for p in sorted(Path(sys.argv[1]).glob("*.wav")):
    with wave.open(str(p)) as w: x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
    x = np.concatenate([np.zeros(NEED_IN, np.int16), x, np.zeros(48000, np.int16)])
    s, db = [], []
    for i in range(0, len(x) - NEED_IN + 1, HOP_IN):
        y = to_model_input(x[i:i + NEED_IN]); r, t = c(y)
        s.append(r.copy()); db.append(dbfs(y)); ms.append(t)
    out[p.stem] = np.array(s, np.float32); out[p.stem + "|db"] = np.array(db, np.float32)
np.savez_compressed(sys.argv[3], **out)
print(len(out) // 2, "clips; inference ms p50/p99/max", *(round(float(v), 1) for v in (*np.percentile(ms, [50, 99]), max(ms))), file=sys.stderr)
