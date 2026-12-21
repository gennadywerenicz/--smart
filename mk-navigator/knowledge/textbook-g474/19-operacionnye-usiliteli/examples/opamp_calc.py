#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор операционных усилителей: числовые проверки перед схемой.
Идея: Геннадий Веренич · Реализация: Muse.
Запуск: python3 opamp_calc.py  (самопроверка на примерах модуля 19)
Все величины в СИ, если не сказано иное."""
import math


def gain_noninv(rf, r1):
    """Усиление неинвертирующего: 1 + Rf/R1."""
    return 1.0 + rf / r1


def gain_inv(rf, r1):
    """Усиление инвертирующего: -Rf/R1."""
    return -rf / r1


def cmrr_diff_amp_db(gain, tol):
    """Оценка CMRR вычитателя на одном ОУ по допуску резисторов.
    gain - дифференциальное усиление, tol - допуск долей (0.001 = 0,1%).
    Худшая оценка: CMRR ~ (1+G)/(4*tol)."""
    return 20.0 * math.log10((1.0 + gain) / (4.0 * tol))


def cmrr_needed_db(v_common, v_err_in):
    """Нужный CMRR: синфазное напряжение / допустимая ошибка на входе."""
    return 20.0 * math.log10(v_common / v_err_in)


def shunt(r_ohm, i_a, vout_fs):
    """Шунт: падение, мощность, нужное усиление до полной шкалы АЦП."""
    v = r_ohm * i_a
    return {"v_shunt": v, "p_w": i_a * i_a * r_ohm, "gain": vout_fs / v}


def sallen_key_lp_r(fc, c1, c2):
    """Саллен-Ки ФНЧ, R1=R2=R: R по fc и конденсаторам.
    Баттерворт при единичном усилении: C1 = 2*C2."""
    return 1.0 / (2.0 * math.pi * fc * math.sqrt(c1 * c2))


def attenuation_db(order, f, fc):
    """Ослабление ФНЧ выше среза, оценка по асимптоте: (f/fc)^order."""
    return 20.0 * order * math.log10(f / fc)


def slew_needed(f_hz, v_peak):
    """Минимальный slew rate для синуса, В/мкс."""
    return 2.0 * math.pi * f_hz * v_peak / 1e6


def gbw_needed(gain, bw_hz, margin=5.0):
    """Нужный GBW: усиление * полоса * запас."""
    return gain * bw_hz * margin


def resistor_noise_nv(r_ohm, t_k=298.0):
    """Шумовая плотность резистора, нВ/sqrt(Гц)."""
    return math.sqrt(4.0 * 1.380649e-23 * t_k * r_ohm) * 1e9


def schmitt_hysteresis(vout_high, vout_low, r1, rf):
    """Ширина гистерезиса неинвертирующего Шмитта."""
    return (vout_high - vout_low) * r1 / rf


def wien_f(r_ohm, c_f):
    """Частота моста Вина."""
    return 1.0 / (2.0 * math.pi * r_ohm * c_f)


def _close(a, b, rel=0.02):
    return abs(a - b) <= rel * abs(b)


def selftest():
    # Примеры модуля 19, цифры сверены с текстом.
    assert _close(gain_noninv(24000, 1000), 25.0)
    assert _close(gain_inv(100000, 10000), -10.0)
    assert _close(cmrr_needed_db(24.0, 0.001), 87.6, 0.01)      # шунт 24 В
    assert _close(cmrr_diff_amp_db(10, 0.01), 48.8, 0.02)       # 1% резисторы
    assert _close(cmrr_diff_amp_db(10, 0.001), 68.8, 0.02)      # 0,1%
    assert _close(cmrr_diff_amp_db(25, 0.001), 76.3, 0.02)      # шунт G=25
    s = shunt(0.010, 10.0, 2.5)
    assert _close(s["v_shunt"], 0.100) and _close(s["p_w"], 1.0)
    assert _close(s["gain"], 25.0)
    assert _close(sallen_key_lp_r(1000, 22e-9, 10e-9), 10700, 0.03)
    assert _close(attenuation_db(2, 5000, 2000), 15.9, 0.03)   # антиалиас
    assert _close(attenuation_db(4, 5000, 2000), 31.8, 0.03)
    assert _close(slew_needed(20000, 5.0), 0.628, 0.01)
    assert _close(gbw_needed(100, 10000), 5e6)
    assert _close(resistor_noise_nv(10000), 12.8, 0.02)
    assert _close(schmitt_hysteresis(5.0, 0.0, 10000, 100000), 0.5)
    assert _close(wien_f(15900, 10e-9), 1000, 0.01)
    print("opamp_calc selftest OK")


if __name__ == "__main__":
    selftest()
