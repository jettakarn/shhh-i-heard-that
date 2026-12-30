"""YAMNet TFLite 推論。直接執行可檢查模型：python classifier.py"""
import csv
import time
from pathlib import Path

import numpy as np

MODELS = Path(__file__).resolve().parent / "models"


class Classifier:
    def __init__(self, model=MODELS / "yamnet.tflite",
                 class_map=MODELS / "yamnet_class_map.csv", threads=2):
        from ai_edge_litert.interpreter import Interpreter
        with open(class_map, newline="", encoding="utf-8") as f:
            self.names = [r["display_name"] for r in csv.DictReader(f)]
        self._it = Interpreter(model_path=str(model), num_threads=threads)
        self._it.allocate_tensors()
        self._in = self._it.get_input_details()[0]
        self._out = self._it.get_output_details()[0]
        self.in_shape = tuple(int(v) for v in self._in["shape"])
        self.out_shape = tuple(int(v) for v in self._out["shape"])
        if (np.prod(self.in_shape) != 15600 or np.prod(self.out_shape) != 521
                or len(self.names) != 521):
            raise RuntimeError(f"模型不符規格：輸入 {self.in_shape}、輸出 "
                               f"{self.out_shape}、類別 {len(self.names)}")

    def check_events(self, events):
        """編號與名稱不符就拒絕啟動，避免監聽到錯的類別。"""
        for e in events:
            for i, name in e.classes.items():
                if self.names[i] != name:
                    raise RuntimeError(f"類別 {i} 應為 {name!r}，"
                                       f"類別表是 {self.names[i]!r}")

    def __call__(self, window):
        """回傳 (521 個分數, 推論毫秒)。"""
        t = time.perf_counter()
        self._it.set_tensor(self._in["index"], window.reshape(self.in_shape))
        self._it.invoke()
        scores = self._it.get_tensor(self._out["index"]).reshape(-1)
        return scores, (time.perf_counter() - t) * 1000


if __name__ == "__main__":
    from engine import EVENTS
    c = Classifier()
    print("輸入 shape", c.in_shape, "輸出 shape", c.out_shape)
    c.check_events(EVENTS)
    print("事件類別編號與名稱：全部相符")
    for label, w in (("靜音", np.zeros(15600, np.float32)),
                     ("1 kHz 正弦波", (0.5 * np.sin(
                         2 * np.pi * 1000 * np.arange(15600) / 16000)
                     ).astype(np.float32))):
        c(w)
        s, ms = c(w)
        top = [(c.names[i], round(float(s[i]), 3)) for i in np.argsort(s)[::-1][:3]]
        print(f"{label}: {top}  {ms:.1f} ms")
