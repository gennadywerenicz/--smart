"""Движение и запись по движению.

Источники по приоритету:
  1. node  — PIR/геркон узлов ESP32-C3 по ESP-NOW через шлюз у базы.
             Самый надёжный: датчик видит то, что камера может не
             различить, и не зависит от картинки.
  2. onvif — события детекта самой камеры (ONVIF). Камера уже
             декодирует свой поток, базе это бесплатно.
  3. frame — детект базой по серым кадрам. Работает из коробки:
             база периодически берёт малый серый кадр с RTSP камеры
             через ffmpeg (FrameMotionSource ниже). Честная цена:
             второе RTSP-подключение к камере и декодирование на
             базе; дождь, снег, паутина и ИК-подсветка дают ложные
             срабатывания. Источники node/onvif в коде базы не живут:
             их события приносит внешний производитель (шлюз узлов,
             ONVIF-поллер) строками в events-inbox.jsonl.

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
import subprocess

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
        self.last_fraction = 0.0   # доля изменений последнего кадра

    def feed(self, frame, now):
        """Кадр на вход; True, если сейчас есть движение."""
        if self.prev is None:
            self.prev = frame
            self.last_fraction = 0.0
            return False
        frac = changed_fraction(self.prev, frame)
        self.last_fraction = frac
        self.prev = frame
        if frac >= self.threshold:
            self.last_motion_at = now
            return True
        if self.last_motion_at is not None and now - self.last_motion_at <= self.hold_seconds:
            return True
        return False


def frame_command(rtsp_url, width, height):
    """Один малый серый кадр с RTSP в stdout: scale, gray, rawvideo.

    Кадр — width*height байт, байт на пиксель. Декодируется при этом
    весь поток камеры, scale режет уже после декодирования, поэтому
    подпоток камеры (frame_rtsp_url в конфиге) заметно дешевле
    основного. Второе подключение к камере: первое держит запись
    в буфер, снимок тревоги открывает третье, короткое.
    """
    return [
        "ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
        "-rtsp_transport", "tcp", "-i", rtsp_url,
        "-frames:v", "1",
        "-vf", f"scale={width}:{height},format=gray",
        "-f", "rawvideo", "-",
    ]


def grab_gray_frame(camera, width, height, timeout_seconds=10):
    """Серый кадр камеры (bytes width*height) или None при ошибке."""
    url = camera.get("frame_rtsp_url") or camera["rtsp_url"]
    try:
        result = subprocess.run(frame_command(url, width, height),
                                capture_output=True,
                                timeout=timeout_seconds)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0 or len(result.stdout) != width * height:
        return None
    return result.stdout


class FrameMotionSource:
    """Источник frame одной камеры: кадр -> MotionDetector -> движение.

    poll_once(now): True — в этом кадре реальное движение (доля
    изменений не ниже порога), False — кадр есть, движения нет,
    None — кадр не получился (камера/поток недоступны). Хвост
    hold_seconds детектора сюда не тащим: окно записи и его хвост
    post_record_seconds ведёт RecordingGate, иначе событие тянулось
    бы hold+post после последнего реального изменения.
    grab_fn подменяется в тестах синтетическими кадрами.
    """

    def __init__(self, camera, threshold=0.02, width=160, height=90,
                 timeout_seconds=10, grab_fn=None):
        self.camera = camera
        self.width = width
        self.height = height
        self.timeout_seconds = timeout_seconds
        self.detector = MotionDetector(threshold=threshold,
                                       hold_seconds=0)
        self._grab = grab_fn or (
            lambda: grab_gray_frame(camera, width, height,
                                    timeout_seconds))

    def poll_once(self, now):
        frame = self._grab()
        if frame is None or len(frame) != self.width * self.height:
            return None
        self.detector.feed(frame, now)
        return self.detector.last_fraction >= self.detector.threshold


def frame_cameras(cfg, camera_mode_fn):
    """Камеры, которым положен frame-детект: режим motion и frame
    в motion_sources. Остальным кадры не берём и камеру не грузим."""
    return [cam for cam in cfg["cameras"]
            if camera_mode_fn(cam, cfg) == "motion"
            and "frame" in cam.get("motion_sources", ())]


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
