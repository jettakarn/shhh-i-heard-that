"""麥克風擷取：PyAudio callback + RAM ring buffer。不寫入任何音訊檔。

直接執行可檢查收音音量：python audio.py [--device N]
"""
import argparse
import threading
import time

import numpy as np

RATE_IN = 48000
RATE_OUT = 16000
DECIM = RATE_IN // RATE_OUT
WINDOW = 15600             # 模型視窗（16 kHz）
HOP_IN = RATE_IN // 2      # 每 0.5 秒推論一次
TAPS = 97
NEED_IN = WINDOW * DECIM + TAPS - 1


def _lowpass():
    """截止約 7 kHz 的 windowed-sinc 低通，避免降頻時混疊。"""
    n = np.arange(TAPS) - (TAPS - 1) / 2
    fc = 7000 / RATE_IN
    h = 2 * fc * np.sinc(2 * fc * n) * np.blackman(TAPS)
    return (h / h.sum()).astype(np.float32)


_FIR = _lowpass()


def to_model_input(pcm48k):
    """NEED_IN 個 int16（48 kHz）-> WINDOW 個 float32（16 kHz，[-1, 1]）。"""
    x = pcm48k.astype(np.float32) / 32768.0
    y = np.convolve(x, _FIR, mode="valid")[::DECIM][:WINDOW]
    return np.clip(y, -1.0, 1.0).astype(np.float32)


def dbfs(x):
    return 20 * np.log10(max(float(np.sqrt(np.mean(np.square(x)))), 1e-6))


class RingBuffer:
    def __init__(self, size=RATE_IN * 2):
        self._buf = np.zeros(size, dtype=np.int16)
        self._size = size
        self._cond = threading.Condition()
        self._total = 0   # 累計寫入
        self._last = -HOP_IN

    def write(self, chunk):
        with self._cond:
            pos = (self._total + np.arange(len(chunk))) % self._size
            self._buf[pos] = chunk
            self._total += len(chunk)
            self._cond.notify_all()

    def read_window(self, timeout):
        """等到有新的 hop 且視窗已滿，回傳最新 NEED_IN 個樣本；逾時回傳 None。"""
        def ready():
            return (self._total >= NEED_IN
                    and self._total - self._last >= HOP_IN)
        with self._cond:
            if not self._cond.wait_for(ready, timeout):
                return None
            self._last = self._total
            pos = np.arange(self._total - NEED_IN, self._total) % self._size
            return self._buf[pos]


class MicError(RuntimeError):
    pass


def list_devices(pa):
    out = []
    for i in range(pa.get_device_count()):
        info = pa.get_device_info_by_index(i)
        if info["maxInputChannels"] > 0:
            out.append((i, info["name"]))
    return out


def pick_device(devices, wanted=None):
    """wanted 可為編號或名稱片段；未指定時依序找 QuadCast、C270、其他 USB。"""
    if wanted is not None:
        if str(wanted).isdigit():
            hits = [d for d in devices if d[0] == int(wanted)]
        else:
            hits = [d for d in devices if str(wanted).lower() in d[1].lower()]
        if hits:
            return hits[0]
        raise MicError(f"找不到指定的輸入裝置：{wanted}")
    for key in ("quadcast", "c270", "webcam", "usb"):
        for d in devices:
            if key in d[1].lower():
                return d
    raise MicError("找不到 USB 麥克風。可用輸入裝置："
                   f"{devices or '無'}；請檢查 USB 或用 --device 指定")


class Microphone:
    STALL_S = 5.0

    def __init__(self, device=None):
        import pyaudio
        self._pyaudio = pyaudio
        self.ring = RingBuffer()
        self.overflows = 0
        self._beat = time.monotonic()
        self._pa = pyaudio.PyAudio()
        try:
            index, self.name = pick_device(list_devices(self._pa), device)
            self._stream = self._pa.open(
                format=pyaudio.paInt16, channels=1, rate=RATE_IN, input=True,
                input_device_index=index, frames_per_buffer=2400,
                stream_callback=self._callback)
        except OSError as e:
            self._pa.terminate()
            raise MicError(f"無法開啟麥克風：{e}") from e
        except MicError:
            self._pa.terminate()
            raise

    def _callback(self, data, frames, time_info, status):
        if status:
            self.overflows += 1
        self.ring.write(np.frombuffer(data, dtype=np.int16))
        self._beat = time.monotonic()
        return None, self._pyaudio.paContinue

    def read_window(self, timeout=0.5):
        pcm = self.ring.read_window(timeout)
        if pcm is None and time.monotonic() - self._beat > self.STALL_S:
            raise MicError("麥克風已停止送出資料（可能被拔除）")
        return None if pcm is None else to_model_input(pcm)

    def close(self):
        try:
            self._stream.close()
        finally:
            self._pa.terminate()


def main():
    ap = argparse.ArgumentParser(description="顯示麥克風音量（不存檔）")
    ap.add_argument("--device")
    ap.add_argument("--seconds", type=float, default=10)
    a = ap.parse_args()
    mic = Microphone(a.device)
    print(f"使用裝置：{mic.name}")
    end = time.monotonic() + a.seconds
    try:
        while time.monotonic() < end:
            w = mic.read_window()
            if w is not None:
                print(f"RMS {dbfs(w):6.1f} dBFS  peak {np.abs(w).max():.3f}")
    finally:
        mic.close()


if __name__ == "__main__":
    main()
