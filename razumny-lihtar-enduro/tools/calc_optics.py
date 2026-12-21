#!/usr/bin/env python3
"""Калькулятор оптики: пиксели на препятствии, люкс/канделы, TTC.

Запуск: python3 tools/calc_optics.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from lihtar.geometry import candela_for_lux, focal_px, object_px

CONFIGS = [
    ("Module3 полный 4608, FOV66 (f=3548)", 4608, 66),
    ("Детектор проекта 1280, f=1774 (кроп+даунсемпл)", None, None),
    ("1280, FOV40 (ESP32-класс)", 1280, 40),
    ("HQ 4056, объектив 16мм FOV22", 4056, 22.2),
]
OBJECTS = [("арматура 12мм", 0.012), ("ветка 50мм", 0.05),
           ("ствол 200мм", 0.20), ("камень 300мм", 0.30),
           ("человек 450мм", 0.45)]
RANGES = (5, 10, 15, 20, 25)


def main():
    for name, width, fov in CONFIGS:
        f = 1774.0 if width is None else focal_px(width, fov)
        print(f"\n{name}: f={f:.0f} px, {f * 3.14159 / 180:.1f} px/град")
        print("  объект          " + "".join(f"{z:>7}м" for z in RANGES))
        for oname, size in OBJECTS:
            row = "".join(f"{object_px(f, size, z):7.1f}" for z in RANGES)
            print(f"  {oname:16s}{row}  px")
    print("\nСила света для освещённости на препятствии, канделы:")
    for z in (10, 15, 20, 25):
        print(f"  {z} м: 3 лк={candela_for_lux(3, z):.0f}  "
              f"5 лк={candela_for_lux(5, z):.0f}  10 лк={candela_for_lux(10, z):.0f}")
    print("\nВремя до препятствия, секунды:")
    for kmh in (20, 30, 40, 50):
        v = kmh / 3.6
        print(f"  {kmh} км/ч: " + "  ".join(f"{z}м={z / v:.2f}" for z in (10, 15, 20, 25)))


if __name__ == "__main__":
    main()
