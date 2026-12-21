#!/usr/bin/env python3
"""Детект движения разницей кадров без ИИ, чистый Python.

Кадр: bytes серых пикселей width*height (в проде - sub-поток,
декодированный и уменьшенный; здесь логика и selftest на синтетике).
Зоны: маска тех же размеров, 1 = детектить, 0 = игнор (дорога, деревья).
Запуск: python3 motion_detect.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import sys


class MotionDetector:
    def __init__(self, width, height, pixel_threshold=25,
                 min_changed_frac=0.005, max_changed_frac=0.6,
                 confirm_frames=2, mask=None):
        self.w, self.h = width, height
        self.pixel_threshold = pixel_threshold
        self.min_frac = min_changed_frac
        # изменилось больше max_frac кадра сразу - это свет (фары/облако),
        # а не объект: такое событие не считаем движением
        self.max_frac = max_changed_frac
        self.confirm_frames = confirm_frames
        self.mask = mask
        self.background = None
        self._streak = 0

    def _changed_frac(self, frame):
        changed = total = 0
        bg = self.background
        for i, px in enumerate(frame):
            if self.mask is not None and not self.mask[i]:
                continue
            total += 1
            if abs(px - bg[i]) > self.pixel_threshold:
                changed += 1
        return changed / total if total else 0.0

    def feed(self, frame):
        """True, когда движение подтверждено confirm_frames кадрами подряд."""
        if len(frame) != self.w * self.h:
            raise ValueError("frame size mismatch")
        if self.background is None:
            self.background = bytearray(frame)
            return False
        frac = self._changed_frac(frame)
        is_motion = self.min_frac <= frac <= self.max_frac
        self._streak = self._streak + 1 if is_motion else 0
        # фон медленно подтягивается к сцене (свет, тени), но не к объекту:
        # обновляем только когда движения нет
        if not is_motion:
            for i, px in enumerate(frame):
                self.background[i] += (px - self.background[i]) // 16
        return self._streak >= self.confirm_frames


def make_frame(w, h, base=100, rect=None, value=200):
    frame = bytearray([base]) * (w * h)
    if rect:
        x, y, rw, rh = rect
        for yy in range(y, y + rh):
            for xx in range(x, x + rw):
                frame[yy * w + xx] = value
    return bytes(frame)


def selftest():
    w, h = 64, 48
    det = MotionDetector(w, h, confirm_frames=2)
    assert det.feed(make_frame(w, h)) is False          # фон
    assert det.feed(make_frame(w, h)) is False          # тихо
    obj = make_frame(w, h, rect=(10, 10, 12, 20))       # объект в кадре
    assert det.feed(obj) is False                       # первый кадр - ещё не событие
    assert det.feed(obj) is True                        # подтверждение
    assert det.feed(make_frame(w, h)) is False          # объект ушёл
    # вспышка света по всему кадру - не движение
    det2 = MotionDetector(w, h, confirm_frames=1)
    det2.feed(make_frame(w, h, base=100))
    assert det2.feed(make_frame(w, h, base=220)) is False
    # маска зоны: объект в игнорируемой половине не детектится
    mask = bytearray(w * h)
    for y in range(h):
        for x in range(w // 2, w):
            mask[y * w + x] = 1                          # детект только справа
    det3 = MotionDetector(w, h, confirm_frames=1, mask=bytes(mask))
    det3.feed(make_frame(w, h))
    assert det3.feed(make_frame(w, h, rect=(2, 10, 12, 20))) is False  # слева
    assert det3.feed(make_frame(w, h, rect=(40, 10, 12, 20))) is True  # справа
    print("motion_detect selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
