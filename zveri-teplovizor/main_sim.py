"""Симуляция: олень пересекает дорогу слева направо, машина 80 км/ч.

Зверь стартует на 100 м слева от оси и идёт поперёк, машина
сближается. Печатает, когда трек подтвердился и какой сигнал дал.
Проверка логики на синтетике, не на настоящем звере.
"""
import math

from zveri import geometry, simulator
from zveri.alert import make_alert
from zveri.config import Config
from zveri.detector import detect
from zveri.tracker import Tracker


def main():
    cfg = Config()
    tracker = Tracker(cfg)
    speed_kmh = 80.0
    dist_m = 100.0
    # Пеленг зверя: от -14 градусов слева к центру и дальше вправо.
    bearing = -14.0
    dt = 1.0 / cfg.fps
    t = 0.0
    first_alert = None
    while dist_m > 25.0:
        frame = simulator.empty_frame(cfg)
        w_px, h_px = geometry.animal_px(cfg, dist_m, 1.5, 1.2)
        cx = cfg.width_px / 2.0 + geometry.focal_px(cfg) * \
            math.tan(math.radians(bearing))
        cy = cfg.height_px * 0.52
        simulator.draw_ellipse(frame, cx, cy, w_px, h_px, 22.0)
        # Тёплый знак справа, неподвижный: тревоги давать не должен.
        simulator.draw_rect(frame, cfg.width_px * 0.85, cfg.height_px * 0.40,
                            6, 10, 15.0)
        alarming = tracker.update(detect(frame, cfg), t)
        if alarming and first_alert is None:
            first_alert = (t, dist_m, make_alert(cfg, alarming[0], speed_kmh))
        if alarming:
            a = make_alert(cfg, alarming[0], speed_kmh)
            print(f"t={t:4.1f} c  дальность ~{dist_m:5.1f} м  сектор {a.sector:6s} "
                  f"{a.level:5s}  ttc {a.ttc_s:4.1f} c  бип каждые {a.beep_period_s:.2f} c")
        # Шаг времени: машина сближается, зверь идёт поперёк ~2 м/с.
        dist_m -= (speed_kmh / 3.6) * dt
        bearing += (2.0 / dist_m) * 57.3 * dt
        t += dt
    if first_alert:
        t0, d0, a0 = first_alert
        print(f"\nПервая тревога: t={t0:.1f} c, дальность ~{d0:.0f} м, "
              f"сектор {a0.sector}, до зверя {a0.ttc_s:.1f} c при {speed_kmh:.0f} км/ч.")
        print(f"Остановочный путь с {speed_kmh:.0f} км/ч (фура, скользко): "
              f"~{geometry.braking_distance_m(speed_kmh):.0f} м. "
              "Система даёт секунды внимания, не тормозит сама.")
    else:
        print("Тревоги не было — что-то сломалось, смотри тесты.")


if __name__ == "__main__":
    main()
