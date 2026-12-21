#!/usr/bin/env python3
"""Шкалирование 4-20 мА / 0-10 В, диагностика NAMUR NE43, бюджет петли.

Кирпич для модуля 41 (файл 03). Чистый Python stdlib.
Использование:
    python3 scaling_4_20ma.py --selftest
    python3 scaling_4_20ma.py 12.0 --lo 0 --hi 10   # мА -> бар
"""
import argparse
import sys

# Пороги NAMUR NE43 (практические): рабочий диапазон и отказ.
NE43_OK_LO, NE43_OK_HI = 3.8, 20.5
NE43_FAIL_LO, NE43_FAIL_HI = 3.6, 21.0


def ma_to_eng(ma, lo, hi):
    """Ток петли -> инженерная величина. 4 мА = lo, 20 мА = hi.

    Не ограничивает результат: выход за шкалу виден вызывающему,
    диагностика -- отдельно через ne43_status().
    """
    return lo + (ma - 4.0) / 16.0 * (hi - lo)


def eng_to_ma(value, lo, hi):
    """Инженерная величина -> ток петли (для калибратора/выхода AO)."""
    if hi == lo:
        raise ValueError("hi == lo: шкала нулевой ширины")
    return 4.0 + (value - lo) / (hi - lo) * 16.0


def ne43_status(ma):
    """'ok' | 'underrange' | 'overrange' | 'fail_low' | 'fail_high'."""
    if ma < NE43_FAIL_LO:
        return "fail_low"      # обрыв / отказ датчика
    if ma > NE43_FAIL_HI:
        return "fail_high"     # отказ датчика / короткое
    if ma < NE43_OK_LO:
        return "underrange"    # ниже шкалы, но датчик жив
    if ma > NE43_OK_HI:
        return "overrange"
    return "ok"


def shunt_voltage(ma, r_ohm=250.0):
    """Напряжение на шунте входа, В. 250 Ом: 4-20 мА -> 1-5 В."""
    return ma / 1000.0 * r_ohm


def loop_ok(u_supply, u_sensor_min, r_shunt, r_cable, i_max_ma=20.0):
    """Хватает ли напряжения петли на верхе шкалы.

    Возвращает (ok, запас_В). Запас меньше ~1 В -- гранично:
    просадка питания срежет верх шкалы (см. файл 03).
    """
    need = u_sensor_min + i_max_ma / 1000.0 * (r_shunt + r_cable)
    return (u_supply >= need, u_supply - need)


def volt_to_eng(v, lo, hi, v_lo=0.0, v_hi=10.0):
    """0-10 В -> инженерная величина. Обрыв неотличим от v_lo."""
    if v_hi == v_lo:
        raise ValueError("v_hi == v_lo")
    return lo + (v - v_lo) / (v_hi - v_lo) * (hi - lo)


def selftest():
    assert abs(ma_to_eng(4.0, 0, 10) - 0.0) < 1e-9
    assert abs(ma_to_eng(12.0, 0, 10) - 5.0) < 1e-9
    assert abs(ma_to_eng(20.0, 0, 10) - 10.0) < 1e-9
    assert abs(ma_to_eng(4.0, -50, 150) - (-50)) < 1e-9
    assert abs(eng_to_ma(5.0, 0, 10) - 12.0) < 1e-9
    # Диагностика: ноль величины и обрыв -- разные вещи.
    assert ne43_status(4.0) == "ok"
    assert ne43_status(0.0) == "fail_low"
    assert ne43_status(3.7) == "underrange"
    assert ne43_status(20.8) == "overrange"
    assert ne43_status(22.0) == "fail_high"
    assert abs(shunt_voltage(4.0) - 1.0) < 1e-9
    assert abs(shunt_voltage(20.0) - 5.0) < 1e-9
    ok, margin = loop_ok(24.0, 12.0, 250.0, 50.0)
    assert ok and abs(margin - 6.0) < 1e-9
    ok, margin = loop_ok(20.0, 12.0, 250.0, 200.0)
    assert not ok and margin < 0
    assert abs(volt_to_eng(5.0, 0, 100) - 50.0) < 1e-9
    print("scaling_4_20ma selftest OK")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ma", nargs="?", type=float, help="ток петли, мА")
    p.add_argument("--lo", type=float, default=0.0)
    p.add_argument("--hi", type=float, default=10.0)
    p.add_argument("--selftest", action="store_true")
    a = p.parse_args(argv)
    if a.selftest:
        return selftest()
    if a.ma is None:
        p.print_help()
        return 2
    print(f"{a.ma:.2f} мА -> {ma_to_eng(a.ma, a.lo, a.hi):.3f} "
          f"[{a.lo}..{a.hi}], статус {ne43_status(a.ma)}, "
          f"на шунте 250 Ом {shunt_voltage(a.ma):.3f} В")
    return 0


if __name__ == "__main__":
    sys.exit(main())
