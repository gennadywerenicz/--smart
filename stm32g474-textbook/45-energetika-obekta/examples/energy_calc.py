#!/usr/bin/env python3
"""Калькулятор энергетики объекта, модуль 45. Только stdlib.

Примеры:
  python3 energy_calc.py load --items "холодильник:100:12,роутер:10:24,свет:60:5"
  python3 energy_calc.py pv --kwp 3 --yield-per-kwp-month 20
  python3 energy_calc.py battery --volts 48 --ah 100 --dod 0.8 --inverter-eff 0.92 --load-kwh-day 3
  python3 energy_calc.py inverter-idle --idle-w 30
  python3 energy_calc.py generator --load-kw 3 --hours 5 --litres-per-kwh 0.32
  python3 energy_calc.py payback --capex 6000 --saving-year 700 --extra-cost-year 150
  python3 energy_calc.py --selftest

Ориентиры выработки/топлива подставляй под свой объект (PVGIS, паспорт,
замер). Калькулятор считает баланс, а не обещает окупаемость.
"""
import argparse
import sys


def positive(name, value):
    if value <= 0:
        raise ValueError(f"{name} должно быть > 0, получено {value}")
    return value


def fraction(name, value):
    if not (0 < value <= 1):
        raise ValueError(f"{name} должно быть долей в (0, 1], получено {value}")
    return value


def load_energy(items):
    """items: список (имя, средняя мощность Вт, часов в сутки).

    Средняя мощность холодильника/насоса — уже с учётом циклов включения,
    а не паспортная мощность компрессора. Пик считается отдельно.
    """
    total_wh = 0.0
    rows = []
    for name, watts, hours in items:
        if watts < 0 or not (0 <= hours <= 24):
            raise ValueError(f"плохая строка нагрузки: {name}:{watts}:{hours}")
        wh = watts * hours
        rows.append((name, watts, hours, wh))
        total_wh += wh
    return total_wh, rows


def parse_items(text):
    items = []
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        parts = chunk.rsplit(":", 2)
        if len(parts) != 3:
            raise ValueError(f"ожидается имя:ватты:часы, получено {chunk!r}")
        items.append((parts[0], float(parts[1]), float(parts[2])))
    if not items:
        raise ValueError("пустой список нагрузок")
    return items


def pv_energy_kwh(kwp, specific_yield_kwh_per_kwp):
    """Выработка = мощность массива * удельная выработка за тот же период.

    Удельная выработка берётся для места/месяца/наклона/азимута
    (например PVGIS), а не из годового среднего для зимнего расчёта.
    """
    positive("kwp", kwp)
    if specific_yield_kwh_per_kwp < 0:
        raise ValueError("удельная выработка не может быть отрицательной")
    return kwp * specific_yield_kwh_per_kwp


def pv_from_sun_hours(kwp, peak_sun_hours, performance_ratio=0.80):
    positive("kwp", kwp)
    if peak_sun_hours < 0:
        raise ValueError("peak_sun_hours не может быть отрицательным")
    fraction("performance_ratio", performance_ratio)
    return kwp * peak_sun_hours * performance_ratio


def battery_usable_kwh(volts, amp_hours, dod, inverter_eff=1.0, discharge_eff=1.0):
    positive("volts", volts)
    positive("ah", amp_hours)
    fraction("dod", dod)
    fraction("inverter_eff", inverter_eff)
    fraction("discharge_eff", discharge_eff)
    return volts * amp_hours * dod * inverter_eff * discharge_eff / 1000.0


def autonomy_days(usable_kwh, load_kwh_day):
    positive("load-kwh-day", load_kwh_day)
    if usable_kwh < 0:
        raise ValueError("usable_kwh не может быть отрицательным")
    return usable_kwh / load_kwh_day


def required_battery_ah(load_kwh_day, days, volts, dod, inverter_eff=0.92):
    positive("load-kwh-day", load_kwh_day)
    positive("days", days)
    positive("volts", volts)
    fraction("dod", dod)
    fraction("inverter_eff", inverter_eff)
    return load_kwh_day * days * 1000.0 / (volts * dod * inverter_eff)


def idle_kwh_day(idle_w):
    if idle_w < 0:
        raise ValueError("idle_w не может быть отрицательным")
    return idle_w * 24.0 / 1000.0


def generator_fuel_litres(load_kw, hours, litres_per_kwh):
    positive("load-kw", load_kw)
    positive("hours", hours)
    positive("litres-per-kwh", litres_per_kwh)
    return load_kw * hours * litres_per_kwh


def simple_payback_years(capex, saving_year, extra_cost_year=0.0):
    """Простая окупаемость без дисконта. None = не окупается никогда."""
    positive("capex", capex)
    net = saving_year - extra_cost_year
    if net <= 0:
        return None
    return capex / net


def selftest():
    total, _ = load_energy([("холодильник", 50, 24), ("роутер", 10, 24), ("свет", 60, 5)])
    assert abs(total - 1740.0) < 1e-9
    assert parse_items("роутер:10:24") == [("роутер", 10.0, 24.0)]
    assert abs(pv_energy_kwh(3, 20) - 60.0) < 1e-9      # декабрьский ориентир
    assert abs(pv_energy_kwh(3, 150) - 450.0) < 1e-9    # июньский ориентир
    assert abs(pv_from_sun_hours(3, 4, 0.8) - 9.6) < 1e-9
    usable = battery_usable_kwh(48, 100, 0.8, 0.92)
    assert abs(usable - 3.5328) < 1e-9
    assert abs(autonomy_days(usable, 3.0) - 1.1776) < 1e-9
    assert abs(required_battery_ah(3, 2, 48, 0.8, 0.92) - 169.836) < 1e-3
    assert abs(idle_kwh_day(30) - 0.72) < 1e-9
    assert abs(generator_fuel_litres(3, 5, 0.32) - 4.8) < 1e-9
    assert abs(simple_payback_years(6000, 700, 150) - 10.909) < 1e-3
    assert simple_payback_years(6000, 100, 150) is None
    print("energy_calc selftest: OK")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("load")
    s.add_argument("--items", required=True, help="имя:средние_ватты:часов_в_сутки,...")

    s = sub.add_parser("pv")
    s.add_argument("--kwp", type=float, required=True)
    s.add_argument("--yield-per-kwp-month", type=float, required=True,
                   help="кВт*ч с 1 кВтp за месяц для твоего места/наклона")

    s = sub.add_parser("battery")
    s.add_argument("--volts", type=float, required=True)
    s.add_argument("--ah", type=float, required=True)
    s.add_argument("--dod", type=float, required=True)
    s.add_argument("--inverter-eff", type=float, default=0.92)
    s.add_argument("--load-kwh-day", type=float)

    s = sub.add_parser("required-battery")
    s.add_argument("--load-kwh-day", type=float, required=True)
    s.add_argument("--days", type=float, required=True)
    s.add_argument("--volts", type=float, required=True)
    s.add_argument("--dod", type=float, required=True)
    s.add_argument("--inverter-eff", type=float, default=0.92)

    s = sub.add_parser("inverter-idle")
    s.add_argument("--idle-w", type=float, required=True)

    s = sub.add_parser("generator")
    s.add_argument("--load-kw", type=float, required=True)
    s.add_argument("--hours", type=float, required=True)
    s.add_argument("--litres-per-kwh", type=float, required=True)

    s = sub.add_parser("payback")
    s.add_argument("--capex", type=float, required=True)
    s.add_argument("--saving-year", type=float, required=True)
    s.add_argument("--extra-cost-year", type=float, default=0.0)

    args = p.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        p.print_help()
        return 2
    try:
        if args.cmd == "load":
            total, rows = load_energy(parse_items(args.items))
            for name, watts, hours, wh in rows:
                print(f"{name}: {watts:g} W x {hours:g} h = {wh:.0f} Wh/сут")
            print(f"ИТОГО: {total:.0f} Wh/сут = {total/1000:.2f} kWh/сут, средняя мощность {total/24:.0f} W")
            print("Пиковая/пусковая мощность этим не определяется: считай отдельно.")
        elif args.cmd == "pv":
            e = pv_energy_kwh(args.kwp, args.yield_per_kwp_month)
            print(f"выработка ~= {e:.0f} kWh/мес = {e/30:.1f} kWh/сут в среднем за месяц")
        elif args.cmd == "battery":
            usable = battery_usable_kwh(args.volts, args.ah, args.dod, args.inverter_eff)
            print(f"номинал = {args.volts*args.ah/1000:.2f} kWh, usable на выходе инвертора ~= {usable:.2f} kWh")
            if args.load_kwh_day:
                print(f"автономность при {args.load_kwh_day:g} kWh/сут ~= {autonomy_days(usable, args.load_kwh_day):.2f} сут (без солнца/генератора)")
        elif args.cmd == "required-battery":
            ah = required_battery_ah(args.load_kwh_day, args.days, args.volts, args.dod, args.inverter_eff)
            print(f"нужно ~= {ah:.0f} Ah при {args.volts:g} V (номинал {ah*args.volts/1000:.1f} kWh)")
        elif args.cmd == "inverter-idle":
            print(f"холостой ход съедает {idle_kwh_day(args.idle_w):.2f} kWh/сут")
        elif args.cmd == "generator":
            print(f"топливо ~= {generator_fuel_litres(args.load_kw, args.hours, args.litres_per_kwh):.1f} л за {args.hours:g} ч")
        elif args.cmd == "payback":
            years = simple_payback_years(args.capex, args.saving_year, args.extra_cost_year)
            print("простая окупаемость: никогда при этих цифрах" if years is None
                  else f"простая окупаемость ~= {years:.1f} лет (без дисконта, замен и роста цен)")
    except ValueError as exc:
        print(f"ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
