"""Состояние базы и журнал событий."""
import json
import os
import threading
import time


class BaseState:
    def __init__(self, cfg):
        self.cfg = cfg
        self.armed = bool(cfg.get("armed", True))
        self.recorders = {}
        self.gates = {}           # камера -> RecordingGate (режим motion)
        self.last_alarm = {}      # камера -> время последней тревоги
        self.events_path = os.path.join(cfg["archive_dir"], "events.jsonl")
        # события движения приходят из главного цикла (inbox) и из
        # frame-потоков камер: ворота и журнал трогаем под замком
        self.motion_lock = threading.Lock()

    def log_event(self, kind, source, detail=""):
        os.makedirs(self.cfg["archive_dir"], exist_ok=True)
        record = {"time": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "kind": kind, "source": source, "detail": detail}
        with open(self.events_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return record

    def alarm_allowed(self, source, now=None):
        """Антиспам: одна тревога с источника за cooldown, и только
        при включённой охране."""
        if not self.armed:
            return False
        now = now or time.time()
        last = self.last_alarm.get(source, 0)
        if now - last < self.cfg["alarm_cooldown_seconds"]:
            return False
        self.last_alarm[source] = now
        return True

    def status(self):
        return {
            "armed": self.armed,
            "cameras": [
                {"name": name, "recording": rec.alive(),
                 "motion": bool(self.gates.get(name)
                                and self.gates[name].active)}
                for name, rec in self.recorders.items()
            ],
        }
