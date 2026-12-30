#!/usr/bin/env python3
"""隱私友善邊緣聲學警示系統：主程式。"""
import argparse
import csv
import dataclasses
import logging
import signal
import sys
import threading
import time
import tomllib
from datetime import datetime
from pathlib import Path

import numpy as np

from audio import MicError, Microphone, dbfs
from engine import COOLDOWN, EVENTS, Engine
from push import Pusher, keys_from_env

HERE = Path(__file__).resolve().parent
STATUS_EVERY_S = 300
log = logging.getLogger("monitor")


def load_config(path):
    """回傳 (events, cooldown)；拼錯的鍵直接報錯。"""
    with open(path, "rb") as f:
        cfg = tomllib.load(f)
    thresholds = cfg.get("thresholds", {})
    cooldown = cfg.get("cooldown", {})
    for section, allowed in ((thresholds, {e.key for e in EVENTS}),
                             (cooldown, {"L1", "L2", "L3"}),
                             (cfg, {"thresholds", "cooldown"})):
        if unknown := set(section) - allowed:
            raise ValueError(f"設定檔有不認得的項目：{sorted(unknown)}")
    for k, v in thresholds.items():
        if not 0 < v <= 1:
            raise ValueError(f"門檻 {k} 必須在 0 到 1 之間")
    events = tuple(dataclasses.replace(
        e, threshold=thresholds.get(e.key, e.threshold)) for e in EVENTS)
    return events, {n: float(cooldown.get(f"L{n}", s))
                    for n, s in COOLDOWN.items()}


class EventLog:
    """events.csv：只存時間、等級、事件、分數。"""

    def __init__(self, path):
        self._path = Path(path)

    def write(self, alert):
        try:
            new = not self._path.exists()
            with open(self._path, "a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new:
                    w.writerow(["time", "level", "event", "score"])
                w.writerow([datetime.now().isoformat(timespec="milliseconds"),
                            f"L{alert.event.level}", alert.event.name,
                            f"{alert.score:.3f}"])
        except OSError as e:
            log.error("無法寫入 events.csv：%s", e)


def run(mic, classify, engine, events_log, stop, pusher=None, names=None):
    """主迴圈。names 有值時印出前 3 名類別。"""
    n, max_ms, peak = 0, 0.0, 0.0
    t0, cpu0 = time.monotonic(), time.process_time()
    while not stop.is_set():
        window = mic.read_window()
        if window is None:
            continue
        scores, ms = classify(window)
        n, max_ms = n + 1, max(max_ms, ms)
        peak = max(peak, float(np.abs(window).max()))
        if names:
            top = np.argsort(scores)[::-1][:3]
            print(" | ".join(f"{names[i]} {scores[i]:.2f}" for i in top),
                  f"| {ms:.1f} ms | {dbfs(window):.0f} dBFS", flush=True)
        alerts = engine.update(scores, time.monotonic())
        for a in alerts:
            if pusher:
                pusher.send(a.event.level, a.event.name)
            events_log.write(a)
            log.warning("觸發 L%d %s 分數 %.2f", a.event.level, a.event.name,
                        a.score)
        wall = time.monotonic() - t0
        if wall >= STATUS_EVERY_S:
            log.info("狀態：%d 次推論，最慢 %.1f ms，CPU %.1f%%（單核=100%%），"
                     "峰值 %.3f，溢位 %d", n, max_ms,
                     (time.process_time() - cpu0) / wall * 100, peak,
                     getattr(mic, "overflows", 0))
            if peak == 0:
                log.error("麥克風全為零，可能被靜音或故障")
            n, max_ms, peak = 0, 0.0, 0.0
            t0, cpu0 = time.monotonic(), time.process_time()


def list_inputs():
    import pyaudio
    from audio import list_devices
    pa = pyaudio.PyAudio()
    try:
        for i, name in list_devices(pa):
            print(i, name)
    finally:
        pa.terminate()


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--list", action="store_true", help="列出輸入裝置")
    ap.add_argument("--device", help="輸入裝置編號或名稱片段")
    ap.add_argument("--debug", action="store_true",
                    help="印出前 3 名類別、分數、推論毫秒")
    ap.add_argument("--no-push", action="store_true", help="不送推播")
    ap.add_argument("--config", default=HERE / "config.toml")
    ap.add_argument("--events", default=HERE / "events.csv",
                    help="事件紀錄檔")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if a.list:
        return list_inputs()
    try:
        events, cooldown = load_config(a.config)
    except (OSError, ValueError) as e:
        sys.exit(f"設定檔錯誤：{e}")
    from classifier import Classifier
    classify = Classifier()
    classify.check_events(events)

    pusher = None
    if not a.no_push:
        if keys := keys_from_env():
            pusher = Pusher(*keys)
        else:
            log.error("未設定 PUSHOVER_USER / PUSHOVER_TOKEN，推播停用，只記錄到 events.csv")

    stop = threading.Event()
    for s in (signal.SIGINT, signal.SIGTERM):
        signal.signal(s, lambda *_: stop.set())
    mic = None
    try:
        mic = Microphone(a.device)
        log.info("開始監聽：%s", mic.name)
        run(mic, classify, Engine(events, cooldown), EventLog(a.events), stop,
            pusher, classify.names if a.debug else None)
    except MicError as e:
        log.error("%s", e)
        return 1  # 非零結束碼讓 systemd 重啟
    finally:
        if pusher:
            pusher.flush(5)
        if mic:
            mic.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
