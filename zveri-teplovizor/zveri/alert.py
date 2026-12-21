"""Сигнал водителю: сектор, цвет, звук. Глаза на дорогу, не на экран.

Наведения лучом тут нет сознательно: лучом зверя надёжно не
отпугнёшь, а время потеряешь. Нужны звук и сектор слева/центр/
справа. Частота бипа растёт с приближением, как парктроник.
"""
from dataclasses import dataclass

from . import geometry
from .config import Config


@dataclass
class Alert:
    sector: str        # left / center / right
    level: str         # warn / alarm
    dist_m: float      # грубая оценка, только для срочности
    ttc_s: float
    beep_hz: float     # частота тона
    beep_period_s: float  # период бипов: меньше — срочнее
    color: str         # yellow / red


def make_alert(cfg: Config, track, speed_kmh: float):
    """Собрать сигнал по тревожному треку. None, если трек не тревожный."""
    if not track.is_alarming(cfg):
        return None
    blob = track.blob
    dist = geometry.est_distance_m(cfg, blob.h)
    ttc = geometry.ttc_s(dist, speed_kmh)
    level = "alarm" if ttc <= cfg.alarm_ttc_s else "warn"
    # Период бипа: от 0.9 с на warn-границе до 0.15 с вплотную.
    # Без скорости машины (ttc=inf) — спокойный warn.
    if ttc == float("inf"):
        period = 0.9
    else:
        period = max(0.15, min(0.9, 0.15 + 0.75 * (ttc / cfg.warn_ttc_s)))
    return Alert(
        sector=geometry.sector(cfg, blob.cx),
        level=level,
        dist_m=dist,
        ttc_s=ttc,
        beep_hz=880.0 if level == "warn" else 1320.0,
        beep_period_s=period,
        color="yellow" if level == "warn" else "red",
    )
