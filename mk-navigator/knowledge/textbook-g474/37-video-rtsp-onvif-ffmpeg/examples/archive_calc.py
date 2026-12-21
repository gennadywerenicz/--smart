#!/usr/bin/env python3
"""Расчёт архива и канала по фактическому битрейту.

Пример: python3 archive_calc.py --cameras 4 --bitrate 3 --activity 0.15 --days 14
Проверка: python3 archive_calc.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import argparse
import sys

GB_PER_DAY_PER_MBPS = 10.8  # 1 Мбит/с * 86400 с / 8 / 1000


def archive_gb(cameras, bitrate_mbps, activity, days, reserve=1.2):
    """activity: доля времени записи 0..1 (1 = непрерывно)."""
    if not 0 <= activity <= 1:
        raise ValueError("activity must be 0..1")
    per_day = cameras * bitrate_mbps * GB_PER_DAY_PER_MBPS * activity
    return per_day * days * reserve


def days_on_disk(disk_gb, cameras, bitrate_mbps, activity, reserve=1.2):
    per_day = cameras * bitrate_mbps * GB_PER_DAY_PER_MBPS * activity * reserve
    return disk_gb / per_day if per_day else float("inf")


def selftest():
    # 1 Мбит/с непрерывно сутки = 10.8 ГБ
    assert abs(archive_gb(1, 1, 1.0, 1, reserve=1.0) - 10.8) < 1e-9
    # пример из модуля: 4 камеры, 3 Мбит/с, активность 15%, 14 суток, запас 20%
    gb = archive_gb(4, 3, 0.15, 14)
    assert abs(gb - 326.592) < 0.01, gb
    # непрерывно те же камеры - около 2.18 ТБ
    assert abs(archive_gb(4, 3, 1.0, 14) - 2177.28) < 0.01
    # обратная задача сходится с прямой
    assert abs(days_on_disk(gb, 4, 3, 0.15) - 14) < 1e-9
    try:
        archive_gb(1, 1, 1.5, 1)
        raise AssertionError("activity>1 must fail")
    except ValueError:
        pass
    print("archive_calc selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cameras", type=int, default=4)
    p.add_argument("--bitrate", type=float, default=3.0,
                   help="фактический битрейт main, Мбит/с (меряй ночью)")
    p.add_argument("--activity", type=float, default=0.15,
                   help="доля записи по движению 0..1")
    p.add_argument("--days", type=float, default=14)
    p.add_argument("--disk-gb", type=float, default=None)
    a = p.parse_args()
    gb = archive_gb(a.cameras, a.bitrate, a.activity, a.days)
    print(f"архив: {gb:.0f} ГБ ({gb/1000:.2f} ТБ) с запасом 20%")
    print(f"канал в базу: {a.cameras * a.bitrate:.1f} Мбит/с (main, непрерывно)")
    if a.disk_gb:
        print(f"диска {a.disk_gb:.0f} ГБ хватит на "
              f"{days_on_disk(a.disk_gb, a.cameras, a.bitrate, a.activity):.1f} суток")
