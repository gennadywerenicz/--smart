#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор транзисторных каскадов: практические приближения.

Идея: Геннадий Веренич · Реализация: Muse.
Единицы: токи мА, сопротивления Ом, напряжения В, S мА/В.
Запуск: python3 kaskad_calc.py  (самопроверка по типовым задачам)
"""
UT = 26.0  # мВ при +25 C


def re_ohm(ie_ma):
    """rэ = 26 мВ / Iэ."""
    return UT / ie_ma


def gm_ma_per_v(ic_ma):
    """Крутизна биполярного gm = Iк/26мВ."""
    return ic_ma / 0.026  # мА/В: 1 мА -> 38,5 мА/В


def parallel(*rs):
    return 1.0 / sum(1.0 / r for r in rs)


def oe(ie_ma, rk_ohm, rn_ohm, re_unshunted_ohm=0.0, h21=100):
    """Каскад ОЭ: Ku, Rвх базы."""
    re = re_ohm(ie_ma)
    rk_load = parallel(rk_ohm, rn_ohm)
    ku = -rk_load / (re + re_unshunted_ohm)
    rin_base = h21 * (re + re_unshunted_ohm)
    return ku, rin_base


def ob(ie_ma, rk_ohm, rn_ohm):
    """Каскад ОБ: Ku, Rвх (примерно rэ)."""
    re = re_ohm(ie_ma)
    ku = parallel(rk_ohm, rn_ohm) / re
    return ku, re


def ok(ie_ma, re_ohm_, rn_ohm, h21=100):
    """Каскад ОК (повторитель): Ku, Rвх базы."""
    re = re_ohm(ie_ma)
    load = parallel(re_ohm_, rn_ohm)
    ku = load / (re + load)
    rin_base = h21 * (re + load)
    return ku, rin_base


def antenna_ie_ma(r_source_ohm):
    """Ток покоя ОБ для согласования входа с источником."""
    return UT / r_source_ohm


def operating_point(e_v, r1_ohm, r2_ohm, re_ohm_, rk_ohm, ube=0.7):
    """ОЭ, одно питание, делитель+эмиттерный резистор.
    Возвращает Uб, Uэ, Iэ мА, Uк, Uкэ."""
    ub = e_v * r2_ohm / (r1_ohm + r2_ohm)
    ue = ub - ube
    ie_ma = ue / re_ohm_ * 1000.0
    uk = e_v - ie_ma / 1000.0 * rk_ohm
    return ub, ue, ie_ma, uk, uk - ue


def amplitude_headroom(uke_v, ic_ma, rk_load_ohm):
    """Запасы амплитуды: вниз к насыщению, вверх к отсечке, В."""
    down = uke_v - 0.3
    up = ic_ma / 1000.0 * rk_load_ohm
    return down, up, min(down, up)


def fet_oi(s_ma_per_v, rd_ohm, rn_ohm, rs_unshunted_ohm=0.0):
    """Каскад ОИ: Ku."""
    rd_load_kohm = parallel(rd_ohm, rn_ohm) / 1000.0
    return -s_ma_per_v * rd_load_kohm / (1.0 + s_ma_per_v * rs_unshunted_ohm / 1000.0)


def fet_os(s_ma_per_v, rs_ohm, rn_ohm):
    """Истоковый повторитель: Ku, Rвых примерно."""
    load_kohm = parallel(rs_ohm, rn_ohm) / 1000.0
    ku = s_ma_per_v * load_kohm / (1.0 + s_ma_per_v * load_kohm)
    rout = parallel(rs_ohm, 1000.0 / s_ma_per_v)
    return ku, rout


def fet_oz_rin(s_ma_per_v):
    """Входное сопротивление ОЗ примерно 1/S, Ом."""
    return 1000.0 / s_ma_per_v


def selftest():
    # Задача 1: ОЭ+ОК, выход ~55 мВ при входе 5 мВ
    assert abs(re_ohm(1.9) - 13.7) < 0.2
    ku2, rin2 = ok(6.2, 1200, 50, h21=200)
    assert abs(ku2 - 0.92) < 0.02 and abs(rin2 - 10400) < 400
    ku1, rin1 = oe(1.9, 1000, rin2, re_unshunted_ohm=24, h21=300)
    assert abs(abs(ku1) - 24) < 1.0
    rin = parallel(rin1, 51)
    uout_mv = 5 * rin / (50 + rin) * abs(ku1) * ku2
    assert abs(uout_mv - 55) < 3, uout_mv
    # Задача 2: ОБ+ОК, выход ~100 мВ при входе 2 мВ
    ku2, rin2 = ok(8.0, 3000, 50, h21=200)
    ku1, rin1 = ob(0.53, 10000, rin2)
    assert abs(ku1 - 104) < 5 and abs(rin1 - 49) < 2
    uout_mv = 2 * rin1 / (50 + rin1) * ku1 * ku2
    assert abs(uout_mv - 100) < 5, uout_mv
    # Антенный вход
    assert abs(antenna_ie_ma(50) - 0.52) < 0.01
    assert abs(antenna_ie_ma(75) - 0.35) < 0.01
    # Рабочая точка из примера 02б
    ub, ue, ie, uk, uke = operating_point(12, 47000, 13000, 1000, 2700)
    assert abs(ie - 1.9) < 0.1 and abs(uke - 5.0) < 0.3
    down, up, amp = amplitude_headroom(uke, ie, parallel(2700, 10000))
    assert amp > 3.5
    # Полевые
    assert abs(fet_oi(10, 5000, 1e12) + 50) < 1
    assert abs(fet_oi(10, 5000, 1e12, 450) + 9.1) < 0.3
    ku, rout = fet_os(20, 1000, 1000)
    assert abs(ku - 0.91) < 0.02 and abs(rout - 48) < 3
    assert abs(fet_oz_rin(20) - 50) < 1
    print("selftest OK: задачи 1/2, антенный вход, точка, полевые")


if __name__ == "__main__":
    selftest()
