#!/usr/bin/env python3
"""Калибровка и неопределённость, модуль 46. Только stdlib.

Примеры:
  python3 calibration_calc.py fit --points "0.2:0,10.3:10,20.5:20,30.4:30,40.6:40"
  python3 calibration_calc.py piecewise --points "0.2:0,10.3:10,20.5:20" --raw 15
  python3 calibration_calc.py stats --values "20.12,20.18,20.09,20.15,20.11"
  python3 calibration_calc.py uncertainty --type-a 0.016 --rect 0.1,0.05 --std 0.03
  python3 calibration_calc.py budget --limits "0.5,0.3,0.05,0.2,0.15"
  python3 calibration_calc.py --selftest

Точки: измеренное_прибором:эталонное. Поправка применяется к сырому
значению только внутри диапазона калибровки; экстраполяция помечается.
"""
import argparse
import math
import sys


def parse_points(text):
    points = []
    for chunk in text.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        raw, ref = chunk.split(":")
        points.append((float(raw), float(ref)))
    if len(points) < 2:
        raise ValueError("нужно минимум две точки")
    return points


def two_point(points):
    """Прямая через первую и последнюю точки: ref = a*raw + b."""
    (x1, y1), (x2, y2) = points[0], points[-1]
    if x1 == x2:
        raise ValueError("сырые значения крайних точек совпадают")
    a = (y2 - y1) / (x2 - x1)
    return a, y1 - a * x1


def least_squares(points):
    """МНК-прямая ref = a*raw + b и остатки (ref - расчёт) по точкам."""
    n = len(points)
    sx = sum(x for x, _ in points)
    sy = sum(y for _, y in points)
    sxx = sum(x * x for x, _ in points)
    sxy = sum(x * y for x, y in points)
    denom = n * sxx - sx * sx
    if denom == 0:
        raise ValueError("все сырые значения одинаковы, прямую не построить")
    a = (n * sxy - sx * sy) / denom
    b = (sy - a * sx) / n
    residuals = [y - (a * x + b) for x, y in points]
    return a, b, residuals


def piecewise(points, raw):
    """Кусочно-линейная поправка. Вне диапазона честно возвращает флаг."""
    pts = sorted(points)
    if raw < pts[0][0] or raw > pts[-1][0]:
        # Экстраполяция по крайнему отрезку — только с явной пометкой.
        if raw < pts[0][0]:
            (x1, y1), (x2, y2) = pts[0], pts[1]
        else:
            (x1, y1), (x2, y2) = pts[-2], pts[-1]
        return y1 + (raw - x1) * (y2 - y1) / (x2 - x1), True
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if x1 <= raw <= x2:
            if x1 == x2:
                return y1, False
            return y1 + (raw - x1) * (y2 - y1) / (x2 - x1), False
    raise AssertionError("недостижимо")


def stats(values):
    if len(values) < 2:
        raise ValueError("для разброса нужно минимум два измерения")
    n = len(values)
    mean = sum(values) / n
    var = sum((v - mean) ** 2 for v in values) / (n - 1)
    sd = math.sqrt(var)
    return {"n": n, "mean": mean, "sd": sd, "sem": sd / math.sqrt(n),
            "min": min(values), "max": max(values), "range": max(values) - min(values)}


def rss(values):
    return math.sqrt(sum(v * v for v in values))


def combined_uncertainty(type_a_sem=0.0, rectangular_half_widths=(), std_uncertainties=()):
    """Стандартная суммарная неопределённость uc.

    type_a_sem: стандартная ошибка среднего s/sqrt(n).
    rectangular: границы +-a без распределения внутри -> u = a/sqrt(3).
    std: уже стандартные неопределённости (например U/k из сертификата).
    """
    parts = []
    if type_a_sem:
        parts.append(type_a_sem)
    parts.extend(a / math.sqrt(3.0) for a in rectangular_half_widths)
    parts.extend(std_uncertainties)
    if not parts:
        raise ValueError("нет ни одного источника неопределённости")
    if any(v < 0 for v in parts):
        raise ValueError("неопределённости не могут быть отрицательными")
    return rss(parts)


def guard_band_accept(error, expanded_u, tolerance):
    """Строгий приём: |ошибка| + U <= допуск. Возвращает (принято, запас)."""
    margin = tolerance - (abs(error) + expanded_u)
    return margin >= 0, margin


def selftest():
    pts = parse_points("0.2:0,10.3:10,20.5:20,30.4:30,40.6:40")
    a, b, res = least_squares(pts)
    assert abs(a - 0.9910618) < 1e-6
    assert abs(b - (-0.2176603)) < 1e-6
    assert max(abs(r) for r in res) < 0.11
    a2, b2 = two_point(pts)
    assert abs(a2 - 40 / 40.4) < 1e-12
    value, extrapolated = piecewise(pts, 15.4)
    assert not extrapolated and abs(value - 15.0) < 1e-9
    _, extrapolated = piecewise(pts, 50.0)
    assert extrapolated
    st = stats([20.12, 20.18, 20.09, 20.15, 20.11])
    assert abs(st["mean"] - 20.13) < 1e-9
    assert abs(st["sd"] - 0.0353553) < 1e-6
    assert abs(st["sem"] - 0.0158114) < 1e-6
    assert abs(rss([0.5, 0.3, 0.05, 0.2, 0.15]) - 0.6363961) < 1e-6
    uc = combined_uncertainty(type_a_sem=st["sem"],
                              rectangular_half_widths=[0.1, 0.05],
                              std_uncertainties=[0.03])
    assert abs(uc - 0.07292) < 1e-4
    ok, margin = guard_band_accept(0.30, 0.15, 0.50)
    assert ok and abs(margin - 0.05) < 1e-9
    ok, _ = guard_band_accept(0.40, 0.15, 0.50)
    assert not ok
    print("calibration_calc selftest: OK")
    return 0


def _floats(text):
    return [float(v) for v in text.split(",") if v.strip()] if text else []


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--selftest", action="store_true")
    sub = p.add_subparsers(dest="cmd")

    s = sub.add_parser("fit")
    s.add_argument("--points", required=True, help="сырое:эталон,...")

    s = sub.add_parser("piecewise")
    s.add_argument("--points", required=True)
    s.add_argument("--raw", type=float, required=True)

    s = sub.add_parser("stats")
    s.add_argument("--values", required=True)

    s = sub.add_parser("uncertainty")
    s.add_argument("--type-a", type=float, default=0.0, help="s/sqrt(n)")
    s.add_argument("--rect", default="", help="границы +-a через запятую")
    s.add_argument("--std", default="", help="стандартные u через запятую")
    s.add_argument("--k", type=float, default=2.0)

    s = sub.add_parser("budget")
    s.add_argument("--limits", required=True, help="пределы составляющих через запятую")

    s = sub.add_parser("accept")
    s.add_argument("--error", type=float, required=True)
    s.add_argument("--u-expanded", type=float, required=True)
    s.add_argument("--tolerance", type=float, required=True)

    args = p.parse_args(argv)
    if args.selftest:
        return selftest()
    if not args.cmd:
        p.print_help()
        return 2
    try:
        if args.cmd == "fit":
            pts = parse_points(args.points)
            a, b, res = least_squares(pts)
            print(f"МНК: исправленное = {a:.8g} * сырое + {b:.8g}")
            for (raw, ref), r in zip(pts, res):
                print(f"  сырое {raw:g}  эталон {ref:g}  остаток {r:+.4g}")
            print(f"макс |остаток| = {max(abs(r) for r in res):.4g}; диапазон калибровки сырого: "
                  f"{min(x for x, _ in pts):g}..{max(x for x, _ in pts):g}, вне его поправка не проверена")
        elif args.cmd == "piecewise":
            value, extrapolated = piecewise(parse_points(args.points), args.raw)
            print(f"исправленное = {value:.6g}" + ("  ВНИМАНИЕ: экстраполяция вне точек калибровки" if extrapolated else ""))
        elif args.cmd == "stats":
            st = stats(_floats(args.values))
            for key in ("n", "mean", "sd", "sem", "min", "max", "range"):
                print(f"{key} = {st[key]:.6g}")
        elif args.cmd == "uncertainty":
            uc = combined_uncertainty(args.type_a, _floats(args.rect), _floats(args.std))
            print(f"uc = {uc:.6g};  U = k*uc = {args.k:g}*{uc:.6g} = {args.k*uc:.6g}")
            print("k=2 даёт около 95% только при примерно нормальном распределении результата.")
        elif args.cmd == "budget":
            limits = _floats(args.limits)
            print(f"RSS пределов = {rss(limits):.6g} (оценка, если составляющие независимы и сравнимы по смыслу)")
            print(f"худшая сумма  = {sum(abs(v) for v in limits):.6g} (гарантированная граница только если каждый предел гарантирован)")
        elif args.cmd == "accept":
            ok, margin = guard_band_accept(args.error, args.u_expanded, args.tolerance)
            print(f"{'ПРИНЯТЬ' if ok else 'НЕ ПРИНИМАТЬ по строгому правилу'}: запас = {margin:.6g} "
                  f"(|ошибка|+U={abs(args.error)+args.u_expanded:.6g}, допуск={args.tolerance:g})")
    except ValueError as exc:
        print(f"ошибка: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
