#!/usr/bin/env python3
"""Энергия канала и срок батареи по фазам (модуль 42, файлы 03/05).

Профиль: список фаз (имя, ток мА, длительность с) на один цикл
отправки + сон остальное время периода. Чистый Python stdlib.
    python3 channel_calc.py --selftest
"""
import sys


def cycle_charge_mas(phases):
    """Заряд активных фаз цикла, мА*с."""
    return sum(ma * sec for _name, ma, sec in phases)


def average_current_ma(phases, period_sec, sleep_ma):
    """Средний ток: активные фазы + сон на остаток периода."""
    active_sec = sum(sec for _n, _ma, sec in phases)
    if active_sec > period_sec:
        raise ValueError("активные фазы длиннее периода")
    charge = cycle_charge_mas(phases) + sleep_ma * (period_sec - active_sec)
    return charge / period_sec


def battery_days(capacity_mah, avg_ma, usable=0.8):
    """Срок батареи в сутках. usable<1: холод, саморазряд, запас."""
    if avg_ma <= 0:
        raise ValueError("avg_ma must be > 0")
    return capacity_mah * usable / avg_ma / 24.0


def duty_cycle_percent(airtime_sec, period_sec):
    """Загрузка эфира, %. Для EU868 поддиапазонов лимит обычно 1%."""
    return airtime_sec / period_sec * 100.0


# Профили-прикидки из файлов 03/05. Цифры -- порядки для метода,
# свой модуль замеряется на столе (пик и фазы), а не берётся отсюда.
PROFILES = {
    "lorawan_sf9_1h": ([("tx", 40, 0.4), ("rx_windows", 12, 0.2)],
                       3600, 0.005),
    "nbiot_1h": ([("register_tx", 200, 3.0)], 3600, 0.005),
    "lte_m1_gnss_1h": ([("gnss_fix", 40, 30), ("lte_tx", 300, 5)],
                       3600, 0.05),
    "wifi_1h": ([("connect_tx", 150, 2.0)], 3600, 0.02),
}


def selftest():
    # Трекер из файла 03: фикс+отправка раз в час, батарея 3000 мАч.
    phases, period, sleep = PROFILES["lte_m1_gnss_1h"]
    avg = average_current_ma(phases, period, sleep)
    assert 0.75 < avg < 0.85, avg
    days = battery_days(3000, avg, usable=1.0)
    assert 145 < days < 165, days  # ~156 суток без запаса usable
    # LoRaWAN раз в час живёт годами -- упирается в саморазряд.
    phases, period, sleep = PROFILES["lorawan_sf9_1h"]
    assert battery_days(3000, average_current_ma(phases, period, sleep)) > 1000
    # NB-IoT при хорошем покрытии -- порядка пары лет.
    phases, period, sleep = PROFILES["nbiot_1h"]
    days = battery_days(3000, average_current_ma(phases, period, sleep))
    assert 400 < days < 900, days
    # Duty cycle: кадр SF12 2 с раз в 200 с = 1% -- предел EU868.
    assert abs(duty_cycle_percent(2.0, 200) - 1.0) < 1e-9
    assert duty_cycle_percent(2.0, 60) > 1.0  # раз в минуту на SF12 нельзя
    # Фазы длиннее периода -- ошибка, а не молчаливый минус сна.
    try:
        average_current_ma([("tx", 100, 10)], 5, 0.01)
        raise AssertionError("period check missed")
    except ValueError:
        pass
    print("channel_calc selftest OK")
    for name, (ph, per, sl) in PROFILES.items():
        avg = average_current_ma(ph, per, sl)
        print(f"  {name}: средний {avg:.3f} мА, "
              f"батарея 3000 мАч ~{battery_days(3000, avg):.0f} сут (usable=0.8)")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
