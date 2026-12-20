"""Конфиг базы: JSON, проверка, секреты только локально.

Запись по умолчанию — по движению (record_mode=motion), а не
постоянная. Режим можно задать общий и отдельно по каждой камере:
motion | continuous | off. Старое значение always понимается как
continuous, чтобы старые конфиги не ломались.
"""
import json
import os

RECORD_MODES = ("motion", "continuous", "off")
MOTION_SOURCES = ("node", "onvif", "frame")   # по приоритету

DEFAULTS = {
    "archive_dir": "~/perimetr-v2-archive",
    "segment_seconds": 600,
    "buffer_segment_seconds": 10,     # короткие сегменты кольцевого буфера
    "retention_days": 14,
    "disk_free_min_gb": 20,
    "record_mode": "motion",          # motion | continuous | off
    "pre_record_seconds": 15,         # предыстория до события из буфера
    "post_record_seconds": 30,        # хвост записи после движения
    "motion_merge_seconds": 60,       # близкие события — одно событие
    "motion_duty_cycle": 0.15,        # доля времени с движением, для расчёта архива
    "motion_threshold": 0.02,         # доля изменившихся пикселей кадра
    # источник frame: база сама берёт малый серый кадр с RTSP камеры
    # (второе подключение к камере, декодирование на базе)
    "frame_interval_seconds": 2,      # как часто брать кадр для детекта
    "frame_width": 160,               # размер серого кадра детекта
    "frame_height": 90,
    "frame_timeout_seconds": 10,      # сколько ждать кадр от камеры
    "clip_max_seconds": 60,           # потолок длины клипа /clip
    "alarm_cooldown_seconds": 120,
    "events_inbox": "",               # JSONL от шлюза узлов/ONVIF; пусто — archive/events-inbox.jsonl
    "web_host": "127.0.0.1",
    "web_port": 8765,
    "web_token": "",
    "telegram_token": "",
    "telegram_chat_ids": [],
    "armed": True,
    "cameras": [],
}


class ConfigError(ValueError):
    pass


def normalize_mode(mode, where="record_mode"):
    if mode == "always":              # старый конфиг
        return "continuous"
    if mode not in RECORD_MODES:
        raise ConfigError(f"{where}: motion, continuous или off, не {mode!r}")
    return mode


def load_config(path):
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    cfg = dict(DEFAULTS)
    cfg.update(raw)
    validate(cfg)
    cfg["archive_dir"] = os.path.expanduser(cfg["archive_dir"])
    if cfg["events_inbox"]:
        cfg["events_inbox"] = os.path.expanduser(cfg["events_inbox"])
    return cfg


def validate(cfg):
    for key, value in DEFAULTS.items():
        cfg.setdefault(key, value)
    cfg["record_mode"] = normalize_mode(cfg["record_mode"])
    if not (60 <= cfg["segment_seconds"] <= 3600):
        raise ConfigError("segment_seconds вне 60..3600")
    if not (2 <= cfg["buffer_segment_seconds"] <= 60):
        raise ConfigError("buffer_segment_seconds вне 2..60")
    if cfg["pre_record_seconds"] < 0 or cfg["post_record_seconds"] < 0:
        raise ConfigError("pre/post_record_seconds не могут быть отрицательными")
    if cfg["motion_merge_seconds"] < 0:
        raise ConfigError("motion_merge_seconds не может быть отрицательным")
    if not (0 < cfg["motion_duty_cycle"] <= 1):
        raise ConfigError("motion_duty_cycle вне (0..1]")
    if cfg["retention_days"] < 1:
        raise ConfigError("retention_days меньше суток")
    if not (0 < cfg["motion_threshold"] <= 1):
        raise ConfigError("motion_threshold вне (0..1]")
    if not (1 <= cfg["frame_interval_seconds"] <= 60):
        raise ConfigError("frame_interval_seconds вне 1..60")
    if not (32 <= cfg["frame_width"] <= 640
            and 32 <= cfg["frame_height"] <= 480):
        raise ConfigError("frame_width/frame_height вне разумного")
    if not (2 <= cfg["frame_timeout_seconds"] <= 60):
        raise ConfigError("frame_timeout_seconds вне 2..60")
    if not (5 <= cfg["clip_max_seconds"] <= 300):
        raise ConfigError("clip_max_seconds вне 5..300")
    names = set()
    for cam in cfg["cameras"]:
        for key in ("name", "rtsp_url"):
            if not cam.get(key):
                raise ConfigError(f"камера без {key}: {cam!r}")
        if not cam["rtsp_url"].startswith("rtsp://"):
            raise ConfigError(f"{cam['name']}: rtsp_url должен начинаться с rtsp://")
        if cam["name"] in names:
            raise ConfigError(f"дубль имени камеры {cam['name']}")
        names.add(cam["name"])
        cam.setdefault("bitrate_mbps", 2.0)
        cam.setdefault("enabled", True)
        # режим камеры: свой или общий из конфига
        cam["record_mode"] = normalize_mode(
            cam.get("record_mode", cfg["record_mode"]),
            f"{cam['name']}.record_mode")
        sources = cam.setdefault("motion_sources", list(MOTION_SOURCES))
        bad = [s for s in sources if s not in MOTION_SOURCES]
        if bad:
            raise ConfigError(f"{cam['name']}: неизвестные источники движения {bad}")
        # порядок в конфиге не важен: приоритет всегда node > onvif > frame
        cam["motion_sources"] = [s for s in MOTION_SOURCES if s in sources]
        cam.setdefault("nodes", [])   # id узлов C3, чьи PIR/герконы будят эту камеру
        # необязательный подпоток для frame-детекта: декодировать
        # малый поток дешевле, чем основной; пусто — берётся rtsp_url
        cam.setdefault("frame_rtsp_url", "")
        if cam["frame_rtsp_url"] and \
                not cam["frame_rtsp_url"].startswith("rtsp://"):
            raise ConfigError(
                f"{cam['name']}: frame_rtsp_url должен начинаться с rtsp://")
    return cfg


def camera_mode(cam, cfg=None):
    if not cam.get("enabled", True):
        return "off"
    if "record_mode" in cam:
        return normalize_mode(cam["record_mode"])
    return normalize_mode((cfg or DEFAULTS)["record_mode"])


def gb_per_day(cameras, motion_duty_cycle=0.15, cfg=None):
    """ГБ архива в сутки с учётом режима каждой камеры.

    continuous — весь поток, motion — поток × доля времени с
    движением (предыстория и хвост уже внутри этой доли, грубо),
    off — ноль.
    """
    total_mbps = 0.0
    for cam in cameras:
        mode = camera_mode(cam, cfg)
        if mode == "continuous":
            total_mbps += cam["bitrate_mbps"]
        elif mode == "motion":
            total_mbps += cam["bitrate_mbps"] * motion_duty_cycle
    return total_mbps * 86400 / 8 / 1000


def gb_per_day_continuous(cameras):
    """ГБ/сутки, если бы все включённые камеры писали постоянно."""
    total_mbps = sum(c["bitrate_mbps"] for c in cameras
                     if c.get("enabled", True))
    return total_mbps * 86400 / 8 / 1000


def retention_estimate_days(cameras, disk_gb, motion_duty_cycle=0.15, cfg=None):
    per_day = gb_per_day(cameras, motion_duty_cycle, cfg)
    return disk_gb / per_day if per_day else float("inf")
