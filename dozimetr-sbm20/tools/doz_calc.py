#!/usr/bin/env python3
"""Калькулятор дозиметра СБМ-20: CPM <-> мкЗв/ч, ошибка, время счёта.

Примеры:
    python3 doz_calc.py cpm 20          # фон 20 CPM -> мкЗв/ч
    python3 doz_calc.py usv 1.0         # 1 мкЗв/ч -> CPM и имп/с
    python3 doz_calc.py time 0.15 5     # сколько считать фон 0,15
                                        # с ошибкой 5%
    python3 doz_calc.py --selftest

Идея: Геннадий Веренич · Реализация: Muse
"""
import math
import sys

# Коэффициент по умолчанию и паспортный разброс по изотопам.
K_DEFAULT = 0.0076   # Co-60, середина
K_MIN = 0.0057       # Ra-226
K_MAX = 0.0093       # Cs-137
DEAD_TIME_S = 190e-6


def cpm_to_usv(cpm, k=K_DEFAULT):
    return cpm * k


def usv_to_cpm(usv, k=K_DEFAULT):
    return usv / k


def deadtime_correct_cps(observed_cps):
    x = observed_cps * DEAD_TIME_S
    if x >= 0.9:
        return observed_cps / 0.1
    return observed_cps / (1.0 - x)


def counting_time_s(usv_h, rel_error, k=K_DEFAULT):
    """Секунд счёта, чтобы статистическая ошибка была rel_error.
    Нужно N = 1/err^2 импульсов, скорость известна из дозы."""
    n_needed = 1.0 / (rel_error ** 2)
    cps = usv_to_cpm(usv_h, k) / 60.0
    return n_needed / cps


def level_name(usv_h):
    if usv_h >= 100:
        return "ОЧЕНЬ ОПАСНО"
    if usv_h >= 10:
        return "ОПАСНО"
    if usv_h >= 1.0:
        return "ПРЕДУПРЕЖДЕНИЕ"
    if usv_h >= 0.3:
        return "фон повышен"
    return "фон в норме"


def selftest():
    assert abs(cpm_to_usv(20) - 0.152) < 0.001
    assert abs(usv_to_cpm(1.0) - 131.6) < 0.1
    assert abs(deadtime_correct_cps(1000) - 1234.6) < 1.0
    # Фон 0,15 мкЗв/ч с ошибкой 10%: N=100, скорость 0,33 имп/с
    # -> около 300 секунд. Быстрее фон не померить, импульсов нет.
    t = counting_time_s(0.15, 0.10)
    assert 280 < t < 330, t
    assert level_name(0.15) == "фон в норме"
    assert level_name(2.0) == "ПРЕДУПРЕЖДЕНИЕ"
    print("doz_calc selftest OK")


def main(argv):
    if len(argv) < 2 or argv[1] == "--selftest":
        selftest()
        return 0
    cmd = argv[1]
    if cmd == "cpm":
        cpm = float(argv[2])
        print(f"{cpm:.0f} CPM = {cpm_to_usv(cpm):.3f} мкЗв/ч "
              f"(разброс по изотопам {cpm_to_usv(cpm, K_MIN):.3f}.."
              f"{cpm_to_usv(cpm, K_MAX):.3f}) - {level_name(cpm_to_usv(cpm))}")
    elif cmd == "usv":
        usv = float(argv[2])
        cpm = usv_to_cpm(usv)
        print(f"{usv} мкЗв/ч = {cpm:.0f} CPM = {cpm/60:.2f} имп/с "
              f"- {level_name(usv)}")
    elif cmd == "time":
        usv = float(argv[2])
        err = float(argv[3]) / 100.0
        t = counting_time_s(usv, err)
        print(f"фон {usv} мкЗв/ч с ошибкой {argv[3]}%: "
              f"считать {t:.0f} с ({t/60:.1f} мин), "
              f"нужно {1/err**2:.0f} импульсов")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
