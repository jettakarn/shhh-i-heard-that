"""音訊處理、推播、主迴圈的測試（全部用假硬體與假網路）。"""
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np
import requests

import audio
import measure
import monitor
from engine import Engine
from push import Pusher


def tone(hz, n=audio.NEED_IN):
    return (16000 * np.sin(2 * np.pi * hz * np.arange(n) / 48000)).astype(np.int16)


class AudioTest(unittest.TestCase):
    def test_resample_shape_and_passband(self):
        y = audio.to_model_input(tone(1000))
        self.assertEqual((y.shape, y.dtype), ((15600,), np.float32))
        self.assertAlmostEqual(np.abs(np.fft.rfft(y)).argmax() * 16000 / 15600,
                               1000, delta=2)
        self.assertAlmostEqual(np.abs(y).max(), 16000 / 32768, delta=0.01)

    def test_no_aliasing(self):
        self.assertLess(np.abs(audio.to_model_input(tone(10000))).max(), 0.001)

    def test_ring_returns_latest_in_order(self):
        r = audio.RingBuffer()
        x = np.arange(200000) % 30000
        for c in np.array_split(x.astype(np.int16), 77):
            r.write(c)
        np.testing.assert_array_equal(r.read_window(0), x[-audio.NEED_IN:])
        self.assertIsNone(r.read_window(0))  # 沒有新的 hop

    def test_prefers_quadcast(self):
        d = [(1, "C270 HD WEBCAM: USB Audio"), (2, "HyperX Quadcast: USB Audio")]
        self.assertEqual(audio.pick_device(d)[0], 2)

    def test_pick_device(self):
        d = [(0, "HDMI"), (2, "C270 HD WEBCAM: USB Audio (hw:2,0)")]
        self.assertEqual(audio.pick_device(d)[0], 2)
        self.assertEqual(audio.pick_device(d, "0")[0], 0)
        with self.assertRaises(audio.MicError):
            audio.pick_device(d[:1])


class PushTest(unittest.TestCase):
    def deliver(self, *results, level=3):
        post = mock.Mock(side_effect=results)
        p = Pusher("USERKEY", "TOKENKEY", post=post, backoff=0)
        with self.assertLogs("push") as logs:
            p.send(level, "測試")
            p.flush(2)
        self.assertNotIn("KEY", "".join(logs.output))
        return post

    def test_retry_rules(self):
        ok, bad, down = (SimpleNamespace(status_code=c) for c in (200, 400, 503))
        net = requests.ConnectionError("token=TOKENKEY")
        self.assertEqual(self.deliver(ok).call_count, 1)
        self.assertEqual(self.deliver(bad).call_count, 1)
        self.assertEqual(self.deliver(net, down, ok).call_count, 3)
        self.assertEqual(self.deliver(net, net, net).call_count, 3)

    def test_payload(self):
        ok = SimpleNamespace(status_code=200)
        d = self.deliver(ok).call_args.kwargs["data"]
        self.assertEqual((d["priority"], d["retry"], d["expire"], d["sound"]),
                         (2, 60, 600, "siren"))
        self.assertEqual(self.deliver(ok, level=2).call_args.kwargs["data"]["priority"], 1)
        self.assertEqual(self.deliver(ok, level=1).call_args.kwargs["data"]["priority"], 0)


class LoopTest(unittest.TestCase):
    def test_offline_still_logs(self):
        """斷網時推播失敗，但偵測與紀錄照常。"""
        stop, logged, reads = threading.Event(), [], []

        class Mic:
            def read_window(self):
                reads.append(1)
                if len(reads) == 2:
                    stop.set()
                return np.zeros(15600, np.float32)

        s = np.zeros(521)
        s[[437, 350]] = 0.9
        post = mock.Mock(side_effect=requests.ConnectionError())
        with self.assertLogs(level="WARNING"):
            p = Pusher("u", "t", post=post, backoff=0)
            monitor.run(Mic(), lambda w: (s, 1.0), Engine(),
                        SimpleNamespace(write=logged.append), stop, p)
            p.flush(2)
        self.assertEqual(len(reads), 2)
        self.assertEqual([a.event.key for a in logged], ["glass_break", "doorbell"])
        self.assertEqual(post.call_count, 6)


class ConfigTest(unittest.TestCase):
    def test_shipped_configs(self):
        here = Path(__file__).parent
        self.assertEqual(monitor.load_config(here / "config.toml"),
                         (monitor.EVENTS, monitor.COOLDOWN))
        self.assertEqual(monitor.load_config(here / "config.measure.toml")[0],
                         monitor.EVENTS)
        self.assertEqual(monitor.load_config(here / "config.measure.toml")[1][1], 5)


class MeasureTest(unittest.TestCase):
    def test_score(self):
        t = [{"start": f"2026-01-01T00:0{i}:00", "end": f"2026-01-01T00:0{i}:10",
              "label": lab} for i, lab in enumerate(["doorbell", "doorbell", "tv"])]
        ev = [{"time": f"2026-01-01T00:0{i}:0{s}.000", "event": "門鈴"}
              for i, s in ((0, 2), (0, 8), (2, 5))]
        self.assertEqual(measure.score(t, ev)["doorbell"],
                         {"tp": 1, "fp": 1, "fn": 1})


if __name__ == "__main__":
    unittest.main()
