"""下載、挑選與轉檔的共用函式。argv：<標註資料目錄> <輸出目錄>"""
import csv, json, random, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, wave
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np

META, OUT = Path(sys.argv[1]), Path(sys.argv[2])
RAW = OUT / "raw"; RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "audio-eval-script/1.0"}
FSD = "https://huggingface.co/datasets/Fhrozen/FSD50k/resolve/main/clips"
ESC = "https://raw.githubusercontent.com/karolpiczak/ESC-50/master/audio"
SUSTAINED = {"smoke_alarm", "siren", "police", "ambulance", "speech", "tv"}
N, RATE = 20, 48000
rng = random.Random(20261230)

labels, info = {}, {}
for s in ("eval", "dev"):
    for r in csv.DictReader(open(META / f"{s}.csv")):
        labels[r["fname"]] = (s, set(r["labels"].split(",")))
    info.update(json.load(open(META / f"{s}_clips_info_FSD50K.json")))

def fsd(pick, n=N):
    ids = sorted(k for k in labels if k in info and pick(info[k]["title"].lower(), *labels[k]))
    rng.shuffle(ids)
    return [(f"{FSD}/{labels[i][0]}/{i}.wav", "FSD50K", info[i]["title"], info[i].get("license", "")) for i in ids[:n]]

def esc(cat):
    seen, out = set(), []
    rows = [r for r in csv.DictReader(open(META / "esc50.csv")) if r["category"] == cat]
    rng.shuffle(rows)
    for r in rows:
        if r["src_file"] not in seen:
            seen.add(r["src_file"]); out.append((f"{ESC}/{r['filename']}", "ESC-50", r["filename"], "CC BY-NC"))
    return out[:N]

def fetch(url):
    p = RAW / re.sub(r"\W+", "_", urllib.parse.unquote(url.split("/")[-2] + "_" + url.split("/")[-1])[-70:])
    if not p.exists():
        p.write_bytes(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60).read())
    r = subprocess.run(["ffmpeg", "-v", "error", "-t", "40", "-i", str(p), "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
                       capture_output=True, check=True)
    return np.frombuffer(r.stdout, np.float32)

def loudest(x, sec):
    """最響 sec 秒的起點。"""
    n = int(sec * RATE)
    if len(x) <= n: return x
    c = np.concatenate([[0], np.cumsum(np.square(x, dtype=np.float64))])
    starts = np.arange(0, len(x) - n + 1, RATE // 10)
    i = starts[np.argmax(c[starts + n] - c[starts])]
    return x[i:i + n]

def level(x):
    """以最響 0.5 秒的 RMS 對齊響度，不削波。"""
    rms = np.sqrt(np.mean(loudest(x, .5) ** 2)); peak = np.abs(x).max()
    return x * min(0.2 / max(rms, 1e-6), 0.95 / max(peak, 1e-6))

def save(name, x):
    f = int(.01 * RATE); x = x.copy(); x[:f] *= np.linspace(0, 1, f); x[-f:] *= np.linspace(1, 0, f)
    with wave.open(str(OUT / name), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes((x * 32767).astype("<i2").tobytes())

def sustain(x):  # 持續音不足 10 秒就重複
    return np.tile(x, int(np.ceil(10 * RATE / len(x))))[:10 * RATE] if len(x) < 10 * RATE else loudest(x, 10)

def build(job):
    label, i, src = job
    try:
        if label == "tv":
            a, b = level(sustain(fetch(src[0][0]))), level(sustain(fetch(src[1][0])))
            x = a + .5 * b; src = ("", "FSD50K 混音", f"{src[0][2]} + {src[1][2]}", f"{src[0][3]} + {src[1][3]}")
        else:
            x = fetch(src[0]); x = sustain(x) if label in SUSTAINED else loudest(x, 5)
        name = f"{label}_{i:02d}.wav"; save(name, level(x))
        return [name, label, *src]
    except Exception as e:
        print("skip", label, src[2] if label != "tv" else "tv", type(e).__name__); return None

