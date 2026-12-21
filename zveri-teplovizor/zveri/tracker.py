"""Трекер: подтверждение кадрами, движение поперёк, рост пятна.

Одно тёплое пятно в одном кадре — ещё не зверь: выхлоп, знак,
нагретый камень. Трек подтверждается confirm_hits кадрами, а
тревога даётся, только если пятно движется поперёк кадра своим
ходом или растёт по мере сближения. Неподвижный тёплый объект
у дороги тревоги не даёт; замёрший в свете фар зверь даст её по
росту пятна, позже бегущего, — это честный предел, не баг.
"""
from dataclasses import dataclass, field

from .config import Config
from .detector import Blob


@dataclass
class Track:
    blob: Blob
    hits: int = 1
    misses: int = 0
    # История (время, cx, площадь) для скорости и роста.
    history: list = field(default_factory=list)

    @property
    def confirmed(self):
        return self._cfg is not None and self.hits >= self._cfg.confirm_hits

    _cfg: object = None

    def cross_speed_px_s(self):
        """Скорость центроида поперёк кадра по крайним точкам истории."""
        if len(self.history) < 2:
            return 0.0
        t0, x0, _ = self.history[0]
        t1, x1, _ = self.history[-1]
        if t1 <= t0:
            return 0.0
        return (x1 - x0) / (t1 - t0)

    def growth_frac_s(self):
        """Рост площади, доля в секунду: сближение с неподвижным зверем."""
        if len(self.history) < 2:
            return 0.0
        t0, _, a0 = self.history[0]
        t1, _, a1 = self.history[-1]
        if t1 <= t0 or a0 <= 0:
            return 0.0
        return ((a1 / a0) - 1.0) / (t1 - t0)

    def is_alarming(self, cfg: Config):
        if not self.confirmed:
            return False
        return (abs(self.cross_speed_px_s()) >= cfg.cross_speed_min_px_s
                or self.growth_frac_s() >= cfg.growth_min_frac_s)


class Tracker:
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.tracks = []

    def update(self, blobs, t_s: float):
        """Один кадр: привязать пятна к трекам, вернуть тревожные треки."""
        cfg = self.cfg
        used = set()
        for tr in self.tracks:
            best = None
            best_d = cfg.assoc_radius_px
            for i, b in enumerate(blobs):
                if i in used:
                    continue
                d = ((b.cx - tr.blob.cx) ** 2 + (b.cy - tr.blob.cy) ** 2) ** 0.5
                if d < best_d:
                    best_d = d
                    best = i
            if best is None:
                tr.misses += 1
            else:
                used.add(best)
                tr.blob = blobs[best]
                tr.hits += 1
                tr.misses = 0
                tr.history.append((t_s, tr.blob.cx, tr.blob.area))
                # История нужна только на окно подтверждения и чуть дольше.
                tr.history = [p for p in tr.history if t_s - p[0] <= 2.0]
        self.tracks = [tr for tr in self.tracks if tr.misses <= cfg.max_misses]
        for i, b in enumerate(blobs):
            if i not in used:
                tr = Track(blob=b, history=[(t_s, b.cx, b.area)])
                tr._cfg = cfg
                self.tracks.append(tr)
        for tr in self.tracks:
            tr._cfg = cfg
        return [tr for tr in self.tracks if tr.is_alarming(cfg)]
