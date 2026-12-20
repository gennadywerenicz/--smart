#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор импульсных источников: ключевые формулы модуля 18.
Идея: Геннадий Веренич · Реализация: Muse
Все величины в СИ. Функции возвращают числа, печать только в main.
"""
import math


def _check(cond, msg):
    # Понятная ошибка вместо деления на ноль / отрицательной индуктивности.
    if not cond:
        raise ValueError(msg)


def buck(vin, vout, iout, f, ripple_frac=0.3):
    _check(vin > 0 and f > 0 and iout > 0, "buck: Vin, f, Iout должны быть > 0")
    _check(0 < vout < vin, f"buck: нужно 0 < Vout < Vin, дано Vout={vout}, Vin={vin} "
                            "(повышение — это boost/SEPIC, не buck)")
    _check(0 < ripple_frac < 2, "buck: ripple_frac разумно 0,1-0,5")
    d = vout / vin
    di = ripple_frac * iout
    ind = (vin - vout) * d / (di * f)
    return {"D": d, "L_H": ind, "Ipk_A": iout + di / 2,
            "Cin_Irms_A": iout * math.sqrt(d * (1 - d))}


def boost(vin, vout, iout, f, eff=0.92, ripple_frac=0.3):
    _check(vin > 0 and f > 0 and iout > 0, "boost: Vin, f, Iout должны быть > 0")
    _check(vout > vin, f"boost: нужно Vout > Vin, дано Vout={vout}, Vin={vin} "
                       "(понижение — это buck/SEPIC, не boost)")
    _check(0 < eff <= 1, "boost: КПД eff в (0, 1]")
    _check(0 < ripple_frac < 2, "boost: ripple_frac разумно 0,1-0,5")
    iin = vout * iout / (eff * vin)
    d = 1 - vin / vout
    di = ripple_frac * iin
    ind = vin * d / (di * f)
    return {"D": d, "L_H": ind, "Iin_A": iin, "Ipk_A": iin + di / 2}


def flyback_dcm(pin_w, lm_h, f, vin):
    _check(pin_w > 0 and lm_h > 0 and f > 0 and vin > 0,
           "flyback_dcm: Pin, Lm, f, Vin должны быть > 0")
    ipk = math.sqrt(2 * pin_w / (lm_h * f))
    ton = lm_h * ipk / vin
    return {"Ipk_A": ipk, "ton_s": ton, "D": ton * f}


def turns_from_b(lm_h, ipk_a, bpk_t, ae_m2):
    _check(lm_h > 0 and ipk_a > 0 and bpk_t > 0 and ae_m2 > 0,
           "turns_from_b: Lm, Ipk, Bpk, Ae должны быть > 0")
    return lm_h * ipk_a / (bpk_t * ae_m2)


def gap_m(n_turns, ae_m2, ind_h):
    _check(n_turns > 0 and ae_m2 > 0 and ind_h > 0,
           "gap_m: витки, Ae, L должны быть > 0")
    return 4 * math.pi * 1e-7 * n_turns ** 2 * ae_m2 / ind_h


def rcd_clamp(llk_h, ipk_a, f, vcl_v, vor_v):
    _check(llk_h > 0 and ipk_a > 0 and f > 0, "rcd_clamp: Llk, Ipk, f должны быть > 0")
    _check(vor_v > 0, "rcd_clamp: Vor должно быть > 0")
    _check(vcl_v > vor_v, f"rcd_clamp: нужно Vcl > Vor, дано Vcl={vcl_v}, Vor={vor_v}; "
                          "при Vcl<=Vor кламп не держит отражённое напряжение, "
                          "мощность уходит в бесконечность")
    p_raw = 0.5 * llk_h * ipk_a ** 2 * f
    p = p_raw * vcl_v / (vcl_v - vor_v)
    return {"P_W": p, "R_Ohm": vcl_v ** 2 / p}


def rc_snubber(f1_hz, f2_hz, cadd_f, v_v, f_sw):
    _check(f1_hz > 0 and f2_hz > 0 and cadd_f > 0 and f_sw > 0,
           "rc_snubber: частоты, Cadd, f_sw должны быть > 0")
    _check(f2_hz < f1_hz, f"rc_snubber: пробный конденсатор должен СНИЗИТЬ частоту "
                          f"звона: f2={f2_hz} не ниже f1={f1_hz} — замер неверен")
    cpar = cadd_f / ((f1_hz / f2_hz) ** 2 - 1)
    lpar = 1 / ((2 * math.pi * f1_hz) ** 2 * cpar)
    r = math.sqrt(lpar / (cpar + cadd_f))
    p = cadd_f * v_v ** 2 * f_sw
    return {"Cpar_F": cpar, "Lpar_H": lpar, "R_Ohm": r, "P_W": p}


def skin_depth_m(f_hz, rho=1.72e-8):
    _check(f_hz > 0 and rho > 0, "skin_depth_m: f и rho должны быть > 0")
    return math.sqrt(rho / (math.pi * f_hz * 4 * math.pi * 1e-7))


def llc_fr(lr_h, cr_f):
    _check(lr_h > 0 and cr_f > 0, "llc_fr: Lr и Cr должны быть > 0")
    return 1 / (2 * math.pi * math.sqrt(lr_h * cr_f))


def gate_driver_ipeak(qg_c, t_sw_s):
    _check(qg_c > 0 and t_sw_s > 0, "gate_driver_ipeak: Qg и t_sw должны быть > 0")
    return qg_c / t_sw_s


def _selftest():
    b = buck(24, 5, 3, 200e3)
    assert abs(b["L_H"] - 22e-6) < 0.5e-6, b
    bo = boost(12, 24, 2, 150e3)
    assert abs(bo["Ipk_A"] - 5.0) < 0.05, bo
    fl = flyback_dcm(28.2, 800e-6, 65e3, 325)
    assert abs(fl["Ipk_A"] - 1.04) < 0.02, fl
    assert abs(turns_from_b(800e-6, 1.04, 0.19, 100e-6) - 44) < 1
    assert abs(gap_m(44, 100e-6, 800e-6) * 1e3 - 0.30) < 0.02
    rc = rcd_clamp(16e-6, 1.04, 65e3, 170, 110)
    assert abs(rc["P_W"] - 1.6) < 0.1 and abs(rc["R_Ohm"] - 18000) < 1000, rc
    sn = rc_snubber(80e6, 40e6, 470e-12, 100, 100e3)
    assert abs(sn["R_Ohm"] - 6.3) < 0.3 and abs(sn["P_W"] - 0.47) < 0.02, sn
    assert abs(skin_depth_m(100e3) * 1e3 - 0.21) < 0.01
    assert abs(llc_fr(25e-6, 100e-9) / 1e3 - 101) < 1
    assert abs(gate_driver_ipeak(200e-9, 40e-9) - 5.0) < 0.01
    # Guard'ы: неверный вход — ValueError с объяснением, не ZeroDivision/минус L.
    for bad in (lambda: buck(5, 24, 3, 200e3),          # Vout>Vin для buck
                lambda: buck(24, 24, 3, 200e3),         # Vout=Vin, L=0
                lambda: boost(24, 12, 2, 150e3),        # Vout<Vin для boost
                lambda: rcd_clamp(16e-6, 1.04, 65e3, 110, 110),  # Vcl=Vor
                lambda: rcd_clamp(16e-6, 1.04, 65e3, 90, 110),   # Vcl<Vor
                lambda: rc_snubber(40e6, 80e6, 470e-12, 100, 100e3),  # f2>f1
                lambda: flyback_dcm(28.2, 0, 65e3, 325),
                lambda: llc_fr(0, 100e-9)):
        try:
            bad()
        except ValueError:
            pass
        else:
            raise AssertionError("guard не сработал")
    print("smps_calc selftest OK")


if __name__ == "__main__":
    _selftest()
    print("buck 24->5V 3A:", buck(24, 5, 3, 200e3))
    print("flyback 24W:", flyback_dcm(28.2, 800e-6, 65e3, 325))
