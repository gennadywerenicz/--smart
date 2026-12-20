"""Движение и запись по движению.

Источники по приоритету:
  1. node  — PIR/геркон узлов ESP32-C3 по ESP-NOW через шлюз у базы.
             Самый надёжный: датчик видит то, что камера может не
             различить, и не зависит от картинки.
  2. onvif — события детекта самой камеры (ONVIF). Камера уже
             декодирует свой поток, базе это бесплатно.
  3. frame — детект базой по серым кадрам подпотока. Запасной:
             дождь, снег, паутина и ИК-подсветка дают ложные
             срабатывания, и декодирование грузит мини-ПК.

RecordingGate — конечный автомат одной камеры: событие движения
открывает окно записи [событие - pre, последнее движение + post],
близкие события склеиваются в одно, тревога антиспамится отдельно
от записи (запись не пропускаем, чат не заваливаем).

Предыстория: в режиме motion база всё равно принимает RTSP и пишет
короткие сегменты в кольцевой буфер на диске; по событию сегменты
окна переносятся в архив, остальные буфер чистит. Так начало
события не теряется, а архив не пухнет постоянной записью.
"""
import re

SOURCE_PRIORITY = {"node": 0, "onvif": 1, "frame": 2}


def changed_fraction(prev, cur, pixel_delta=25):
    if len(prev) != len(cur) or not prev:
        return 1.0
    changed = sum(1 for a, b in zip(prev, cur) if abs(a - b) > pixel_delta)
    return changed / len(prev)


class MotionDetector:
    """Детект по кадрам (источник frame): движение есть, пока доля
    изменений выше порога, и ещё hold_seconds после последнего."""

    def __init__(self, threshold=0.02, hold_seconds=30):
        self.threshold = threshold
        self.hold_seconds = hold_seconds
        self.prev = None
        self.last_motion_at = None

    def feed(self, frame, now):
        """Кадр на вход; True, если сейчас есть движение."""
        if self.prev is None:
            self.prev = frame
            return False
        frac = changed_fraction(self.prev, frame)
        self.prev = frame
        if frac >= self.threshold:
            self.last_motion_at = now
            return True
        if self.last_motion_at is not None and now - self.last_motion_at <= self.hold_seconds:
            return True
        return False


class RecordingGate:
    """Окно записи одной камеры по событиям движения.

    trigger(source, now) -> dict:
      started  — открылось новое событие (не склейка)
      merged   — событие приклеилось к предыдущему
      alarm    — можно тревожить (антиспам cooldown прошёл)
      keep_from/keep_until — окно сегментов, которое держать в архиве
    tick(now) -> True, если окно только что закрылось.
    """

    def __init__(self, pre_seconds=15, post_seconds=30,
                 merge_seconds=60, alarm_cooldown_seconds=120,
                 allowed_sources=("node", "onvif", "frame")):
        self.pre = pre_seconds
        self.post = post_seconds
        self.merge = merge_seconds
        self.cooldown = alarm_cooldown_seconds
        self.allowed = tuple(allowed_sources)
        self.active = False
        self.event_start = None      # первое движение текущего события
        self.last_motion = None
        self.last_event_end = None   # конец прошлого окна (для склейки)
        self.last_alarm = None
        self.best_source = None      # источник с высшим приоритетом в событии

    def keep_window(self):
        if self.event_start is None:
            return (None, None)
        return (self.event_start - self.pre,
                (self.last_motion or self.event_start) + self.post)

    def trigger(self, source, now):
        if source not in SOURCE_PRIORITY:
            raise ValueError(f"неизвестный источник движения {source!r}")
        if source not in self.allowed:
            return {"started": False, "merged": False, "alarm": False,
                    "ignored": True, "keep_from": None, "keep_until": None}
        merged = False
        started = False
        if self.active:
            merged = True
        elif (self.last_event_end is not None
              and now - self.last_event_end <= self.merge):
            # близкое событие после хвоста: то же событие, окно тянем
            # от прежнего начала, чтобы архив не резался на куски
            merged = True
            self.active = True
            if self.event_start is None:
                self.event_start = now
        else:
            started = True
            self.active = True
            self.event_start = now
            self.best_source = source
        if (self.best_source is None
                or SOURCE_PRIORITY[source] < SOURCE_PRIORITY[self.best_source]):
            self.best_source = source
        self.last_motion = now
        alarm = (self.last_alarm is None
                 or now - self.last_alarm >= self.cooldown)
        if alarm:
            self.last_alarm = now
        keep_from, keep_until = self.keep_window()
        return {"started": started, "merged": merged, "alarm": alarm,
                "ignored": False, "source": self.best_source,
                "keep_from": keep_from, "keep_until": keep_until}

    def tick(self, now):
        """Закрыть окно, когда хвост после последнего движения вышел."""
        if not self.active:
            return False
        if now - (self.last_motion or now) > self.post:
            self.active = False
            self.last_event_end = (self.last_motion or now) + self.post
            return True
        return False

    def recording(self, now):
        return self.active and now - (self.last_motion or now) <= self.post


def parse_node_event(line):
    """Строка от шлюза узлов C3 (USB/UART) -> событие или None.

    Формат шлюза: NODE <id> PIR|REED 0|1   (1 — сработало)
    Heartbeat и мусор игнорируются.
    """
    m = re.match(r"^NODE\s+(\S+)\s+(PIR|REED)\s+([01])\s*$", line.strip())
    if not m or m.group(3) != "1":
        return None
    return {"source": "node", "node": m.group(1),
            "kind": "pir" if m.group(2) == "PIR" else "reed"}


def parse_onvif_motion(xml_text):
    """ONVIF-уведомление камеры -> True/False/None.

    Ищем тему движения и состояние: камеры разных брендов пишут
    по-разному (MotionAlarm, IsMotion, CellMotionDetector...),
    поэтому честно: True — движение есть, False — явно нет,
    None — не поняли, такое событие не будит запись.
    """
    text = xml_text or ""
    if not re.search(r"Motion", text, re.I):
        return None
    m = re.search(r'(?:IsMotion|State|Value)\s*=\s*"(true|false|1|0)"',
                  text, re.I)
    if not m:
        # тема движения есть, состояния нет — считаем срабатыванием
        return True if re.search(r"MotionAlarm|CellMotion", text) else None
    return m.group(1).lower() in ("true", "1")
