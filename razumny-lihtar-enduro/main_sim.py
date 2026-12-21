#!/usr/bin/env python3
"""Симуляция сближения с препятствием: детектор + Калман + ПИД.

Запуск: python3 main_sim.py
Сцена: камень 0.30 м, сближение 20 -> 6 м за 6 с, вибрация кадра
синус + шум. Печатает долю кадров с детектом и ошибку луча.
Это проверка контура на синтетике, не дорожный тест.
"""
import math

import numpy as np

from lihtar import Config, Controller, detect
from lihtar.simulator import make_frame


def main():
    cfg = Config()
    ctl = Controller(cfg)
    prev = None
    detected = 0
    frames = 0
    errors = []
    beam_frames = 0
    for i in range(180):
        t = i / 30.0
        range_m = 20.0 - 14.0 * t / 6.0
        bearing = 3.0 - 0.35 * t
        vib_x = 6.0 * math.sin(2 * math.pi * 7 * t)
        vib_y = 4.0 * math.sin(2 * math.pi * 11 * t + 1.0)
        frame = make_frame(cfg, range_m=range_m, bearing_x_deg=bearing,
                           vib_dx_px=vib_x, vib_dy_px=vib_y, seed=i)
        det = detect(prev, frame, cfg)
        prev = frame
        jitter_deg = abs(vib_x) / cfg.focal_px * 57.3
        cmd = ctl.update(det, t, dot_jitter_deg=jitter_deg)
        frames += 1
        if det is not None:
            detected += 1
        if cmd["beam_on"]:
            beam_frames += 1
            errors.append(abs(cmd["servo_x_deg"] - bearing))
    print(f"кадров: {frames}, с детектом: {detected} ({detected / frames:.0%})")
    print(f"луч включён кадров: {beam_frames}")
    if errors:
        print(f"ошибка луча по X: средняя {np.mean(errors):.2f} град, "
              f"макс {np.max(errors):.2f} град (пятно {cfg.beam_spot_deg} град)")
    print(f"финальное состояние: {cmd['state']}, TTC {cmd['ttc_s']:.2f} с")


if __name__ == "__main__":
    main()
