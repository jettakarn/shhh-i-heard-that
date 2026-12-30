#!/usr/bin/env python3
"""下載量測用音檔並轉成 48 kHz 單聲道。音檔依標題 / 標籤隨機挑選，不看模型分數。

用法：prepare_audio.py <標註資料目錄> <輸出目錄>
"""
from audio_tools import *

def commons(titles):
    q = urllib.parse.urlencode({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url|extmetadata",
                                "titles": "|".join("File:" + t for t in titles)})
    d = json.load(urllib.request.urlopen(urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + q, headers=UA), timeout=30))
    return [(p["imageinfo"][0]["url"].split("?")[0],  # 去掉追蹤參數，否則快取檔名會相同
              "Wikimedia Commons", p["title"],
             p["imageinfo"][0]["extmetadata"].get("LicenseShortName", {}).get("value", ""))
            for p in d["query"]["pages"].values() if "imageinfo" in p]

SIREN = ["Pneumatic Air Raid Siren.wav", "Air raid alarm in China.ogg", "Air Raid Alert - Ukraine during russian invasion 2022.ogg",
         "Air Raid Siren.wav", "Motorsirene - Feuerwehralarm.ogg", "אזעקה.ogg", "BABS - Allgemeiner Alarm.ogg",
         "Civil-defense-siren-constant.ogg", "Tornado Siren II-Delilah-747233690.wav", "Sirène d'alerte - Signal d'essai.ogg"]
SMOKE = {"404161", "388709", "382614", "372087", "369847", "82797", "182401", "210513"}
sets = {
    "smoke_alarm": [x for x in fsd(lambda t, s, l: True, 10**6) if x[0].split("/")[-1][:-4] in SMOKE],
    "glass_break": esc("glass_breaking"), "baby_cry": esc("crying_baby"), "dog_bark": esc("dog"),
    "scream": fsd(lambda t, s, l: s == "eval" and "Screaming" in l and "scream" in t),
    "explosion": fsd(lambda t, s, l: "Explosion" in l and not l & {"Gunshot_and_gunfire", "Fireworks"} and "explo" in t),
    "doorbell": fsd(lambda t, s, l: "Doorbell" in l and re.search("door ?bell", t)),
    "siren": commons(SIREN) + [x for x in fsd(lambda t, s, l: "war siren" in t)],
    "police": fsd(lambda t, s, l: "Siren" in l and re.search("police|polizei|policia", t) and "ambul" not in t),
    "ambulance": fsd(lambda t, s, l: "Siren" in l and re.search("ambul", t)),
    "speech": fsd(lambda t, s, l: s == "eval" and "Speech" in l and not l & {"Shout", "Screaming", "Alarm", "Crying_and_sobbing"}),
}
music = fsd(lambda t, s, l: s == "eval" and "Music" in l and "Speech" not in l)
voice = fsd(lambda t, s, l: s == "dev" and "Speech" in l and not l & {"Shout", "Screaming", "Alarm", "Crying_and_sobbing"})

sets["tv"] = list(zip(voice, music))
for s in sets["siren"]:  # Commons 會限速，先逐一下載
    for wait in (15, 30, 60, 60):
        try: fetch(s[0]); break
        except urllib.error.HTTPError as e: print("wait", e.code, s[2]); time.sleep(wait)
    time.sleep(1.5)
jobs = [(l, i, s) for l, ss in sets.items() for i, s in enumerate(ss)]
with ThreadPoolExecutor(8) as ex: rows = [r for r in ex.map(build, jobs) if r]
with open(OUT / "sources.csv", "w", newline="") as f:
    w = csv.writer(f); w.writerow(["file", "label", "url", "source", "title", "license"]); w.writerows(rows)
import hashlib
for l in sets:
    files = [r[0] for r in rows if r[1] == l]
    unique = len({hashlib.sha256((OUT / f).read_bytes()).digest() for f in files})
    print(l, len(files)); assert unique == len(files), f"{l} 有重複音檔"
