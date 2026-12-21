#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Калькулятор электропривода: практические приближения модуля 22.

Идея: Геннадий Веренич · Реализация: Muse.
Единицы СИ: момент Н·м, инерция кг·м², скорость рад/с (об/мин — где
сказано), ток А. Запуск: python3 drive_calc.py (самопроверка по
сквозному примеру модуля: пик 0,77 Н·м, RMS 0,32 Н·м).
"""
import math


def rpm_to_rad_s(n_rpm):
    return n_rpm * 2.0 * math.pi / 60.0


def reflect_inertia(j_load, gear_ratio):
    """Инерция нагрузки к валу мотора: J/N^2."""
    return j_load / gear_ratio ** 2


def reflect_torque(t_load, gear_ratio, eta=0.9):
    """Момент нагрузки к валу мотора: T/(N*eta)."""
    return t_load / (gear_ratio * eta)


def screw_torque(force_n, lead_m, eta=0.9):
    """Момент винта от осевой силы: F*p/(2*pi*eta)."""
    return force_n * lead_m / (2.0 * math.pi * eta)


def screw_inertia(mass_kg, lead_m):
    """Инерция массы на винте: m*(p/2pi)^2."""
    return mass_kg * (lead_m / (2.0 * math.pi)) ** 2


def belt_inertia(mass_kg, radius_m):
    """Инерция массы на ремне/рейке: m*r^2."""
    return mass_kg * radius_m ** 2


def cycle_torques(j_total, alpha, t_load_reflected):
    """Моменты фаз: разгон, ход, торможение (трение помогает)."""
    t_acc = j_total * alpha + t_load_reflected
    t_const = t_load_reflected
    t_dec = -j_total * alpha + t_load_reflected
    return t_acc, t_const, t_dec


def rms_torque(phases):
    """RMS-момент цикла. phases: список (момент, время)."""
    total_t = sum(t for _, t in phases)
    return math.sqrt(sum(tq ** 2 * t for tq, t in phases) / total_t)


def current_loop(l_h, r_ohm, f_bw_hz):
    """PI тока: Kp [В/А], Ki [В/(А·с)], Ti [с]."""
    w = 2.0 * math.pi * f_bw_hz
    kp = l_h * w
    ki = r_ohm * w
    return kp, ki, kp / ki


def speed_loop(j_total, kt, f_bw_hz):
    """PI скорости: Kp [А/(рад/с)], Ki [А/рад], Ti [с]."""
    w = 2.0 * math.pi * f_bw_hz
    kp = j_total * w / kt
    ti = 4.0 / w
    return kp, kp / ti, ti


def position_kp(f_bw_hz):
    """P позиции [1/с] от полосы."""
    return 2.0 * math.pi * f_bw_hz


def following_error(velocity, kp_p, ff_fraction=0.0):
    """Ошибка следования на постоянной скорости, те же единицы, что
    позиция: e = v*(1-ff)/Kp_p."""
    return velocity * (1.0 - ff_fraction) / kp_p


def trapezoid(distance, v_max, accel):
    """Трапеция/треугольник: (время всего, пиковая скорость, время хода)."""
    if distance >= v_max ** 2 / accel:
        t_acc = v_max / accel
        t_const = (distance - v_max ** 2 / accel) / v_max
        return 2.0 * t_acc + t_const, v_max, t_const
    v_peak = math.sqrt(distance * accel)
    return 2.0 * v_peak / accel, v_peak, 0.0


def resonance(k_nm_per_rad, j_motor, j_reflected):
    """Антирезонанс и резонанс двух масс, Гц."""
    f_ar = math.sqrt(k_nm_per_rad / j_reflected) / (2.0 * math.pi)
    f_r = math.sqrt(k_nm_per_rad * (1.0 / j_motor + 1.0 / j_reflected)) \
        / (2.0 * math.pi)
    return f_ar, f_r


def braking_energy(j_total, omega, mass_kg=0.0, height_m=0.0):
    """Энергия остановки, Дж: кинетическая + потенциальная."""
    return 0.5 * j_total * omega ** 2 + mass_kg * 9.81 * height_m


def brake_resistor(v_bus_on, i_chopper_max):
    """Сопротивление по току чоппера и пиковая мощность: (Ом, Вт)."""
    r = v_bus_on / i_chopper_max
    return r, v_bus_on ** 2 / r


def dc_motor(voltage, r_ohm, kt, current):
    """ДПТ: (момент, скорость рад/с) при заданном токе."""
    torque = kt * current
    omega = (voltage - current * r_ohm) / kt  # Ke = Kt в СИ
    return torque, omega


def _close(a, b, tol=0.02):
    return abs(a - b) <= tol * max(1.0, abs(b))


def selftest():
    # Сквозной пример модуля: J_L=0.05, T_L=3, N=10, eta=0.9, J_m=2e-4.
    j_ref = reflect_inertia(0.05, 10)
    assert _close(j_ref, 5e-4, 1e-9), j_ref
    t_ref = reflect_torque(3.0, 10, 0.9)
    assert _close(t_ref, 0.333, 0.01), t_ref
    j_tot = j_ref + 2e-4
    alpha = rpm_to_rad_s(1200) / 0.2
    t_acc, t_const, t_dec = cycle_torques(j_tot, alpha, t_ref)
    assert _close(t_acc, 0.77, 0.02), t_acc
    assert _close(t_dec, -0.11, 0.05), t_dec
    t_rms = rms_torque([(t_acc, 0.2), (t_const, 0.8),
                        (t_dec, 0.2), (0.0, 0.8)])
    assert _close(t_rms, 0.32, 0.03), t_rms
    # Винт из файла 01.
    assert _close(screw_torque(590, 0.01, 0.9), 1.04, 0.01)
    assert _close(screw_inertia(50, 0.01), 1.27e-4, 0.02)
    # Каскад из файла 02.
    kp_i, ki_i, ti_i = current_loop(1e-3, 0.5, 1000)
    assert _close(kp_i, 6.28, 0.01) and _close(ti_i, 0.002, 0.01)
    kp_v, ki_v, ti_v = speed_loop(j_tot, 0.1, 100)
    assert _close(kp_v, 4.4, 0.02), kp_v
    assert _close(ti_v, 0.00637, 0.01), ti_v
    kp_p = position_kp(15)
    assert _close(following_error(rpm_to_rad_s(1200), kp_p), 1.33, 0.02)
    assert _close(following_error(rpm_to_rad_s(1200), kp_p, 0.95),
                  0.067, 0.05)
    # Траектория из файла 03.
    t_all, v_peak, t_const = trapezoid(0.5, 0.5, 2.0)
    assert _close(t_all, 1.25, 1e-9) and _close(t_const, 0.75, 1e-9)
    t_all, v_peak, t_const = trapezoid(0.05, 0.5, 2.0)
    assert _close(v_peak, 0.316, 0.01) and t_const == 0.0
    # Резонанс из файла 03.
    f_ar, f_r = resonance(200, 2e-4, 5e-4)
    assert _close(f_ar, 101, 0.02), f_ar
    assert _close(f_r, 188, 0.02), f_r
    # Торможение и ДПТ из файла 04.
    assert _close(braking_energy(0.01, rpm_to_rad_s(3000)), 493, 0.01)
    r_brake, p_peak = brake_resistor(700, 10)
    assert _close(r_brake, 70, 1e-9) and _close(p_peak, 7000, 1e-9)
    torque, omega = dc_motor(24, 1.0, 0.05, 4.0)
    assert _close(torque, 0.2, 1e-9) and _close(omega, 400, 1e-9)
    print("drive_calc selftest OK: пик %.2f Н·м, RMS %.2f Н·м, "
          "Kp_v %.1f А/(рад/с), f_ar %.0f Гц" % (t_acc, t_rms, kp_v, f_ar))


if __name__ == "__main__":
    selftest()
