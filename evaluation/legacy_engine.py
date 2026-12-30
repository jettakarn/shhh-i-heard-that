"""移除「持續警笛」之前的決策引擎（2026-12-30），只供消融實驗重現 A0–A4。"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Event:
    key: str
    name: str
    level: int
    classes: dict  # 類別編號 -> AudioSet 名稱（啟動時與類別表核對）
    threshold: float
    windows: int
    # 任一排除類別達到 exclude_at 時，該視窗視為未達門檻
    exclude: dict = field(default_factory=dict)
    exclude_at: float = 0.30


EVENTS = (
    Event("smoke_alarm", "煙霧/火警警報", 3,
          {393: "Smoke detector, smoke alarm", 394: "Fire alarm"}, 0.30, 3),
    Event("glass_break", "玻璃破碎", 3, {437: "Shatter"}, 0.30, 1),
    Event("scream", "尖叫", 3, {11: "Screaming"}, 0.40, 2),
    Event("siren", "持續警笛", 2,
          {390: "Siren", 391: "Civil defense siren"}, 0.40, 3,
          exclude={317: "Police car (siren)"}),
    Event("explosion", "爆裂聲", 2,
          {420: "Explosion", 428: "Burst, pop"}, 0.40, 1),
    Event("baby_cry", "嬰兒哭聲", 1, {20: "Baby cry, infant cry"}, 0.40, 3),
    Event("doorbell", "門鈴", 1, {349: "Doorbell", 350: "Ding-dong"}, 0.30, 1),
    Event("dog_bark", "狗吠", 1, {70: "Bark"}, 0.40, 2),
)
COOLDOWN = {3: 60.0, 2: 120.0, 1: 180.0}


@dataclass(frozen=True)
class Alert:
    event: Event
    score: float


class Engine:
    def __init__(self, events=EVENTS, cooldown=None):
        self.events = tuple(events)
        self.cooldown = dict(COOLDOWN if cooldown is None else cooldown)
        self._last = {}
        self._count = {e.key: 0 for e in self.events}

    def update(self, scores, now):
        """輸入一個視窗的 521 個分數與單調時鐘秒數，回傳警示（高等級在前）。

        冷卻期間仍會累計連續視窗，所以冷卻結束時聲音若還在，會再次警示。
        """
        alerts = []
        for e in self.events:
            score = max(float(scores[i]) for i in e.classes)
            excluded = any(scores[i] >= e.exclude_at for i in e.exclude)
            if excluded or not score >= e.threshold:  # NaN 也視為未達門檻
                self._count[e.key] = 0
                continue
            self._count[e.key] += 1
            if self._count[e.key] < e.windows:
                continue
            last = self._last.get(e.key)
            if last is not None and now - last < self.cooldown[e.level]:
                continue
            self._last[e.key] = now
            alerts.append(Alert(e, score))
        return sorted(alerts, key=lambda a: -a.event.level)
