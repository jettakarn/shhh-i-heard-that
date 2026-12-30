"""Pushover 推播：背景執行緒，只送事件名稱與時間。絕不記錄金鑰。"""
import itertools
import logging
import os
import queue
import threading
import time

import requests

log = logging.getLogger("push")

URL = "https://api.pushover.net/1/messages.json"
PRIORITY = {
    3: {"priority": 2, "retry": 60, "expire": 600, "sound": "siren"},
    2: {"priority": 1},
    1: {"priority": 0},
}
ATTEMPTS = 3


def keys_from_env():
    """任一環境變數未設定時回傳 None。"""
    user = os.environ.get("PUSHOVER_USER")
    token = os.environ.get("PUSHOVER_TOKEN")
    return (user, token) if user and token else None


class Pusher:
    def __init__(self, user, token, post=requests.post, backoff=2.0):
        self._auth = {"user": user, "token": token}
        self._post = post
        self._backoff = backoff
        self._queue = queue.PriorityQueue(maxsize=50)
        self._seq = itertools.count()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def send(self, level, name):
        """排入佇列後立即返回；高等級先送。"""
        try:
            self._queue.put_nowait((-level, next(self._seq), name, time.time()))
        except queue.Full:
            log.error("推播佇列已滿，捨棄：%s", name)

    def _run(self):
        while True:
            neg, _, name, when = self._queue.get()
            try:
                self._deliver(-neg, name, when)
            except Exception as e:
                log.error("推播失敗：%s（%s）", name, type(e).__name__)
            finally:
                self._queue.task_done()

    def _deliver(self, level, name, when):
        data = {**self._auth, **PRIORITY[level], "title": f"L{level} 聲音警示",
                "message": f"{name}（{time.strftime('%H:%M:%S', time.localtime(when))}）",
                "timestamp": int(when)}
        for attempt in range(1, ATTEMPTS + 1):
            try:
                code = self._post(URL, data=data, timeout=10).status_code
            except requests.RequestException as e:
                # 只記類型：例外內容可能帶有請求細節
                reason = type(e).__name__
            else:
                if code < 400:
                    log.info("已推播 L%d %s，偵測後 %.1f 秒", level, name,
                             time.time() - when)
                    return True
                reason = f"HTTP {code}"
                if code < 500:
                    log.error("推播被拒，不重試：%s（%s）", name, reason)
                    return False
            log.warning("推播第 %d/%d 次失敗：%s（%s）", attempt, ATTEMPTS,
                        name, reason)
            if attempt < ATTEMPTS:
                time.sleep(self._backoff * attempt)
        log.error("推播放棄：%s", name)
        return False

    def flush(self, timeout):
        """最多等 timeout 秒讓佇列送完。"""
        end = time.monotonic() + timeout
        while self._queue.unfinished_tasks and time.monotonic() < end:
            time.sleep(0.05)
