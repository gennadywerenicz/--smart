#!/usr/bin/env python3
"""Тепловой/механический калькулятор модуля 44. Только stdlib.

Примеры:
  python3 thermal_calc.py junction --power 12 --ambient 55 --rjc 1.0 --rcs 0.3 --rsa 3.0
  python3 thermal_calc.py required-rsa --power 12 --ambient 55 --tj-target 125 --rjc 1.0 --rcs 0.3
  python3 thermal_calc.py enclosure --power 40 --area 0.6 --h 6
  python3 thermal_calc.py airflow --power 150 --delta-t 8
  python3 thermal_calc.py cable --current 5 --length 10 --section 1.5 --voltage 24
  python3 thermal_calc.py slab --thickness-mm 3 --area-cm2 20 --k 205
  python3 thermal_calc.py dewpoint --temp 20 --rh 70
  python3 thermal_calc.py bolt --torque 1.5 --diameter-mm 4
  python3 thermal_calc.py expansion --alpha-ppm 23 --length-mm 200 --delta-t 40
  python3 thermal_calc.py --selftest

Это оценка для выбора, а не замена даташита, теплового моделирования и замера.
"""
import argparse
import math
import sys


def positive(name, value):
    if value <= 0:
        raise ValueError(f"{name} должно быть > 0, получено {value}")
    return value


def junction_temp(power_w, ambient_c, rjc, rcs, rsa):
    """Tj = Ta + P*(Rjc+Rcs+Rsa), все R в K/W."""
    positive("power", power_w)
    if min(rjc, rcs, rsa) < 0:
        raise ValueError("тепловые сопротивления не могут быть отрицательными")
    return ambient_c + power_w * (rjc + rcs + rsa)


def required_rsa(power_w, ambient_c, tj_target_c, rjc, rcs):
    positive("power", power_w)
    rsa = (tj_target_c - ambient_c) / power_w - rjc - rcs
    if rsa < 0:
        raise ValueError(
            "цель недостижима даже с идеальным радиатором: "
            "снижай мощность/температуру внутри или бери корпус с меньшим Rjc"
        )
    return rsa


def slab_resistance(thickness_mm, area_cm2, k_w_mk):
    """R = L/(k*A) для плоской стенки; L в м, A в м2 внутри формулы."""
    positive("thickness", thickness_mm)
    positive("area", area_cm2)
    positive("k", k_w_mk)
    return (thickness_mm / 1000.0) / (k_w_mk * area_cm2 / 10000.0)


def enclosure_delta_t(power_w, area_m2, h_w_m2k):
    """Грубая оценка закрытого корпуса: dT = P/(h*A). h зависит от ориентации/покрытия."""
    positive("power", power_w)
    positive("area", area_m2)
    positive("h", h_w_m2k)
    return power_w / (h_w_m2k * area_m2)


def airflow_m3_h(power_w, delta_t_k, rho=1.2, cp=1005.0):
    """Расход воздуха, уносящего power при нагреве воздуха на delta_t."""
    positive("power", power_w)
    positive("delta-t", delta_t_k)
    return power_w * 3600.0 / (rho * cp * delta_t_k)


def cable(current_a, length_one_way_m, section_mm2, voltage_v=None,
          temp_c=20.0, rho20=0.0175, alpha=0.00393):
    """Медный кабель: сопротивление петли (туда+обратно), падение, нагрев.

    rho20 в Ом*мм2/м. Возвращает dict. Допустимый ток по нагреву/изоляции
    здесь НЕ определяется: он зависит от прокладки и берётся из норм/даташита.
    """
    positive("current", current_a)
    positive("length", length_one_way_m)
    positive("section", section_mm2)
    rho = rho20 * (1.0 + alpha * (temp_c - 20.0))
    r_loop = 2.0 * rho * length_one_way_m / section_mm2
    drop = current_a * r_loop
    result = {
        "rho_ohm_mm2_m": rho,
        "r_loop_ohm": r_loop,
        "drop_v": drop,
        "heat_w_total": current_a * drop,
        "heat_w_per_m_cable": current_a * drop / length_one_way_m,
    }
    if voltage_v:
        positive("voltage", voltage_v)
        result["drop_percent"] = 100.0 * drop / voltage_v
    return result


def section_for_drop(current_a, length_one_way_m, max_drop_v, temp_c=20.0):
    positive("current", current_a)
    positive("length", length_one_way_m)
    positive("max-drop", max_drop_v)
    rho = 0.0175 * (1.0 + 0.00393 * (temp_c - 20.0))
    return 2.0 * rho * length_one_way_m * current_a / max_drop_v


def dew_point_c(temp_c, rh_percent):
    """Формула Магнуса, ориентир для обычных температур."""
    if not (0 < rh_percent <= 100):
        raise ValueError("rh должно быть в диапазоне (0, 100]")
    a, b = 17.27, 237.7
    alpha = math.log(rh_percent / 100.0) + a * temp_c / (b + temp_c)
    return b * alpha / (a - alpha)


def bolt_preload_n(torque_nm, diameter_mm, k_factor=0.20):
    """F ~= T/(K*d). K сильно зависит от смазки/покрытия: 0.12..0.25 и шире."""
    positive("torque", torque_nm)
    positive("diameter", diameter_mm)
    positive("k-factor", k_factor)
    return torque_nm / (k_factor * diameter_mm / 1000.0)


def thermal_expansion_mm(alpha_ppm_k, length_mm, delta_t_k):
    positive("length", length_mm)
    return alpha_ppm_k * 1e-6 * length_mm * delta_t_k


def natural_freq_hz(static_deflection_mm):
    """f0 опоры по её статическому прогибу под весом: f=(1/2pi)*sqrt(g/delta)."""
    positive("deflection", static_deflection_mm)
    return math.sqrt(9.81 / (static_deflection_mm / 1000.0)) / (2.0 * math.pi)


def selftest():
    assert abs(junction_temp(12, 55, 1.0, 0.3, 3.0) - 106.6) < 1e-9
    assert abs(required_rsa(12, 55, 125, 1.0, 0.3) - 4.5333333) < 1e-6
    assert abs(enclosure_delta_t(40, 0.6, 6) - 11.1111111) < 1e-6
    assert abs(airflow_m3_h(150, 8) - 55.970149) < 1e-5
    c = cable(5, 10, 1.5, voltage_v=24)
    assert abs(c["drop_v"] - 1.1666667) < 1e-6
    assert abs(c["drop_percent"] - 4.8611111) < 1e-6
    assert abs(section_for_drop(5, 10, 0.5) - 3.5) < 1e-9
    assert abs(dew_point_c(20, 70) - 14.3563) < 1e-3
    assert abs(bolt_preload_n(1.5, 4) - 1875.0) < 1e-9
    assert abs(thermal_expansion_mm(23, 200, 40) - 0.184) < 1e-12
    assert abs(natural_freq_hz(2.0) - 11.1465) < 1e-3
    # Алюминиевая стенка 3 мм, 20 см2: теплопроводность почти не мешает.
    assert abs(slab_resistance(3, 20, 205) - 0.007317) < 1e-5
    try:
        required_rsa(50, 80, 100, 1.0, 0.3)
    except ValueError:
        pass
    else:
        raise AssertionError("недостижимая цель должна давать ValueError")
    print("thermal_calc selftest: OK")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("junction")
    s.add_argument("--power", type=float, required=True)
    s.add_argument("--ambient", type=float, required=True)
    s.add_argument("--rjc", type=float, required=True)
    s.add_argument("--rcs", type=float, default=0.0)
    s.add_argument("--rsa", type=float, required=True)

    s = sub.add_parser("required-rsa")
    s.add_argument("--power", type=float, required=True)
    s.add_argument("--ambient", type=float, required=True)
    s.add_argument("--tj-target", type=float, required=True)
    s.add_argument("--rjc", type=float, required=True)
    s.add_argument("--rcs", type=float, default=0.0)

    s = sub.add_parser("enclosure")
    s.add_argument("--power", type=float, required=True)
    s.add_argument("--area", type=float, required=True)
    s.add_argument("--h", type=float, default=6.0)

    s = sub.add_parser("airflow")
    s.add_argument("--power", type=float, required=True)
    s.add_argument("--delta-t", type=float, required=True)

    s = sub.add_parser("cable")
    s.add_argument("--current", type=float, required=True)
    s.add_argument("--length", type=float, required=True, help="в одну сторону, м")
    s.add_argument("--section", type=float, required=True)
    s.add_argument("--voltage", type=float)
    s.add_argument("--temp", type=float, default=20.0)

    s = sub.add_parser("slab")
    s.add_argument("--thickness-mm", type=float, required=True)
    s.add_argument("--area-cm2", type=float, required=True)
    s.add_argument("--k", type=float, required=True)

    s = sub.add_parser("dewpoint")
    s.add_argument("--temp", type=float, required=True)
    s.add_argument("--rh", type=float, required=True)

    s = sub.add_parser("bolt")
    s.add_argument("--torque", type=float, required=True)
    s.add_argument("--diameter-mm", type=float, required=True)
    s.add_argument("--k-factor", type=float, default=0.20)

    s = sub.add_parser("expansion")
    s.add_argument("--alpha-ppm", type=float, required=True)
    s.add_argument("--length-mm", type=float, required=True)
    s.add_argument("--delta-t", type=float, required=True)

    args = p.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        p.print_help()
        return 2
    try:
        if args.cmd == "junction":
            print(f"Tj = {junction_temp(args.power, args.ambient, args.rjc, args.rcs, args.rsa):.1f} C")
        elif args.cmd == "required-rsa":
            print(f"Rsa <= {required_rsa(args.power, args.ambient, args.tj_target, args.rjc, args.rcs):.2f} K/W")
        elif args.cmd == "enclosure":
            print(f"dT корпуса ~= {enclosure_delta_t(args.power, args.area, args.h):.1f} K (оценка, проверить замером)")
        elif args.cmd == "airflow":
            print(f"расход ~= {airflow_m3_h(args.power, args.delta_t):.1f} m3/h; вентилятор с фильтром бери с запасом x2..x3 по давлению/расходу")
        elif args.cmd == "cable":
            r = cable(args.current, args.length, args.section, args.voltage, args.temp)
            for key, value in r.items():
                print(f"{key} = {value:.4g}")
        elif args.cmd == "slab":
            print(f"R стенки = {slab_resistance(args.thickness_mm, args.area_cm2, args.k):.4f} K/W")
        elif args.cmd == "dewpoint":
            print(f"точка росы ~= {dew_point_c(args.temp, args.rh):.1f} C")
        elif args.cmd == "bolt":
            print(f"преднатяг ~= {bolt_preload_n(args.torque, args.diameter_mm, args.k_factor):.0f} N (K-фактор даёт большой разброс)")
        elif args.cmd == "expansion":
            print(f"удлинение = {thermal_expansion_mm(args.alpha_ppm, args.length_mm, args.delta_t):.3f} mm")
    except ValueError as exc:
        print(f"ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
