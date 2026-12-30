"""決策引擎測試：python3 -m unittest -v"""
import unittest

from engine import EVENTS, Engine

BY_KEY = {e.key: e for e in EVENTS}


def scores(**kw):
    s = [0.0] * 521
    for key, v in kw.items():
        s[next(iter(BY_KEY[key].classes))] = v
    return s


def keys(alerts):
    return [a.event.key for a in alerts]


class EngineTest(unittest.TestCase):
    def setUp(self):
        self.e = Engine()

    def test_consecutive_windows(self):
        s = scores(baby_cry=0.9)
        self.assertEqual(keys(self.e.update(s, 0.0)), [])
        self.assertEqual(keys(self.e.update(s, 0.5)), [])
        self.assertEqual(keys(self.e.update(s, 1.0)), ["baby_cry"])

    def test_interruption_resets_count(self):
        s = scores(baby_cry=0.9)
        for t, x in enumerate((s, s, scores(baby_cry=0.39), s, s)):
            self.assertEqual(self.e.update(x, t), [])
        self.assertEqual(keys(self.e.update(s, 9)), ["baby_cry"])

    def run_smoke(self, pattern):
        """pattern 中 1 為達門檻的視窗；回傳觸發的位置。"""
        e = Engine()
        return [i for i, c in enumerate(pattern)
                if e.update(scores(smoke_alarm=0.9 if c == "1" else 0.0), i * 0.5)]

    def test_smoke_alarm_tolerates_pauses(self):
        self.assertEqual(self.run_smoke("1.1...1"), [6])
        self.assertEqual(self.run_smoke("1......1"), [])
        self.assertEqual(self.run_smoke("1.1.....1"), [])   # 橫跨 9 個視窗
        self.assertEqual(self.run_smoke("111"), [2])        # 原本的連續 3 個仍成立

    def test_no_repeat_alert_after_sound_stops(self):
        e = Engine(cooldown={1: 1, 2: 1, 3: 1})
        s = scores(smoke_alarm=0.9)
        self.assertEqual([len(e.update(s, i * 0.5)) for i in range(3)], [0, 0, 1])
        for i in range(3, 12):
            self.assertEqual(e.update(scores(), i * 0.5), [])

    def test_instant_events(self):
        for key in ("glass_break", "scream", "explosion", "doorbell"):
            self.assertEqual(keys(Engine().update(scores(**{key: 0.9}), 0)), [key])

    def test_cooldown_per_level(self):
        for key, cd in (("glass_break", 60), ("explosion", 120), ("doorbell", 180)):
            e, s = Engine(), scores(**{key: 0.9})
            self.assertEqual(len(e.update(s, 100)), 1)
            self.assertEqual(e.update(s, 100 + cd - 0.1), [])
            self.assertEqual(len(e.update(s, 100 + cd)), 1)

    def test_cooldown_is_per_event(self):
        self.e.update(scores(glass_break=0.9), 0)
        self.assertEqual(keys(self.e.update(scores(doorbell=0.9), 1)), ["doorbell"])

    def test_group_uses_max_and_threshold_is_inclusive(self):
        s = [0.0] * 521
        s[349], s[350] = 0.1, 0.30
        self.assertEqual(self.e.update(s, 0)[0].score, 0.30)

    def test_highest_level_first(self):
        a = self.e.update(scores(doorbell=0.9, explosion=0.9, glass_break=0.9), 0)
        self.assertEqual(keys(a), ["glass_break", "explosion", "doorbell"])

    def test_sirens_are_not_monitored(self):
        s = [0.0] * 521
        for i in (316, 317, 318, 319, 390, 391):
            s[i] = 0.99
        for t in range(6):
            self.assertEqual(self.e.update(s, t), [])

    def test_spec_table(self):
        self.assertEqual(
            [(e.level, sorted(e.classes), e.threshold, e.windows) for e in EVENTS],
            [(3, [393, 394], .3, 3), (3, [437], .3, 1), (3, [11], .4, 1),
             (2, [420, 428], .4, 1), (1, [20], .4, 3),
             (1, [349, 350], .3, 1), (1, [70], .4, 2)])


if __name__ == "__main__":
    unittest.main()
