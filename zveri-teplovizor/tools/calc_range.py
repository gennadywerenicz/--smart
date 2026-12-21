"""Калькулятор дальности: пиксели на звере, время, тормозной путь.

Запуск из корня проекта: python3 tools/calc_range.py
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from zveri import geometry
from zveri.config import Config


def main():
    cfg = Config()
    print(f"Сенсор {cfg.width_px}x{cfg.height_px}, поле {cfg.fov_x_deg} град, "
          f"f={geometry.focal_px(cfg):.0f} px, "
          f"пиксель {cfg.fov_x_deg / cfg.width_px:.3f} град")
    print(f"\n{'Дист.':>6} {'1 px':>7} {'Олень 1.5x1.2':>14} {'Лось 2.5x2.0':>13} "
          f"{'Кабан 1.2x0.9':>13} {'Кадр':>7}")
    for dist in (30, 50, 80, 100, 120, 150):
        deer = geometry.animal_px(cfg, dist, 1.5, 1.2)
        moose = geometry.animal_px(cfg, dist, 2.5, 2.0)
        boar = geometry.animal_px(cfg, dist, 1.2, 0.9)
        print(f"{dist:>5}м {geometry.pixel_size_m(cfg, dist):>6.2f}м "
              f"{deer[0]:>6.0f} x {deer[1]:<5.0f}px "
              f"{moose[0]:>5.0f} x {moose[1]:<5.0f}px "
              f"{boar[0]:>5.0f} x {boar[1]:<5.0f}px "
              f"{geometry.frame_width_m(cfg, dist):>5.0f}м")
    print("\nВремя до зверя и остановочный путь (фура, decel 3.5 м/с^2, реакция 1 c):")
    for speed in (50, 80, 90):
        print(f"  {speed} км/ч: 80 м = {geometry.ttc_s(80, speed):.1f} c, "
              f"100 м = {geometry.ttc_s(100, speed):.1f} c, "
              f"остановка ~{geometry.braking_distance_m(speed):.0f} м")
    print("\nВывод: олень пятном с формой 50-80 м, движущимся пятном до ~120 м.")
    print("Лось дальше, кабан ближе. Стекло для тепловизора непрозрачно: камера снаружи.")


if __name__ == "__main__":
    main()
