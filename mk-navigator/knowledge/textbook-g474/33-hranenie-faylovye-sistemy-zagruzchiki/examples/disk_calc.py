#!/usr/bin/env python3
"""disk_calc.py — ёмкость RAID и время перезаписи массива.

Чистый Python без зависимостей. Примеры:
    python3 disk_calc.py raid 5 4 2      # RAID5, 4 диска по 2 ТБ
    python3 disk_calc.py raid 10 4 2
    python3 disk_calc.py rebuild 2 150   # 2 ТБ при 150 МБ/с
    python3 disk_calc.py --selftest

Идея: Геннадий Веренич · Реализация: Muse
"""
import sys


def raid_usable(level, n, size_tb):
    """Полезная ёмкость в ТБ. Диски одинаковые, размер — меньшего."""
    if n < 1 or size_tb <= 0:
        raise ValueError("нужны диски и положительный размер")
    if level == 0:
        return n * size_tb, 0
    if level == 1:
        if n < 2:
            raise ValueError("RAID1 минимум 2 диска")
        return size_tb, n - 1
    if level == 5:
        if n < 3:
            raise ValueError("RAID5 минимум 3 диска")
        return (n - 1) * size_tb, 1
    if level == 6:
        if n < 4:
            raise ValueError("RAID6 минимум 4 диска")
        return (n - 2) * size_tb, 2
    if level == 10:
        if n < 4 or n % 2:
            raise ValueError("RAID10: чётное число, минимум 4")
        return n // 2 * size_tb, 1  # гарантированно 1, удачно — по одному в паре
    raise ValueError("уровни: 0, 1, 5, 6, 10")


def rebuild_hours(size_tb, mbps):
    """Часы полной перезаписи одного диска: ТБ -> МБ / скорость."""
    return size_tb * 1_000_000 / mbps / 3600


def selftest():
    assert raid_usable(0, 4, 2) == (8, 0)
    assert raid_usable(1, 2, 2) == (2, 1)
    assert raid_usable(5, 4, 2) == (6, 1)
    assert raid_usable(6, 4, 2) == (4, 2)
    assert raid_usable(10, 4, 2) == (4, 1)
    # 2 ТБ при 150 МБ/с — около 3,7 часа: окно уязвимости RAID5
    assert abs(rebuild_hours(2, 150) - 3.70) < 0.05
    for bad in [(5, 2, 2), (10, 3, 2), (6, 3, 2)]:
        try:
            raid_usable(*bad)
            raise AssertionError(f"должно было упасть: {bad}")
        except ValueError:
            pass
    print("selftest OK: RAID 0/1/5/6/10, rebuild, отказы")


def main(argv):
    if argv == ["--selftest"]:
        selftest()
        return 0
    if len(argv) == 4 and argv[0] == "raid":
        level, n, size = int(argv[1]), int(argv[2]), float(argv[3])
        usable, tol = raid_usable(level, n, size)
        print(f"RAID{level}: {n} x {size:g} ТБ -> полезно {usable:g} ТБ, "
              f"гарантированно переживает отказов: {tol}")
        print("RAID не бэкап: удаление и шифровальщик зеркалятся мгновенно.")
        return 0
    if len(argv) == 3 and argv[0] == "rebuild":
        h = rebuild_hours(float(argv[1]), float(argv[2]))
        print(f"перезапись {argv[1]} ТБ при {argv[2]} МБ/с: ~{h:.1f} ч "
              f"под нагрузкой дольше")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
