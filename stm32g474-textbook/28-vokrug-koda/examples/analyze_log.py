#!/usr/bin/env python3
"""Анализ CSV-лога чёрного ящика, только stdlib (без matplotlib).

Отвечает на вопросы разбора аварии: сколько строк, какой максимум тока
и температуры, когда был FAULT, были ли разрывы по времени МК, сколько
мусорных строк. График — plot_log.py, здесь цифры для протокола.

Запуск: python3 analyze_log.py log_sample.csv [--current-limit-ma 100000]
"""
import argparse
import csv


def analyze(path, current_limit_ma=None):
    rows, bad, faults = [], 0, []
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            try:
                rec = {
                    "t_ms": int(row["t_ms"]),
                    "current_ma": int(row["current_ma"]),
                    "temp_c": int(row["temp_c"]),
                    "voltage_mv": int(row["voltage_mv"]),
                    "state": row.get("state", ""),
                    "error": row.get("error", ""),
                }
            except (KeyError, TypeError, ValueError):
                bad += 1
                continue
            rows.append(rec)
            if rec["state"] == "FAULT" or rec["error"] not in ("", "OK"):
                faults.append(rec)
    if not rows:
        return {"rows": 0, "bad": bad}
    gaps = []
    for a, b in zip(rows, rows[1:]):
        dt = b["t_ms"] - a["t_ms"]
        # dt<0: переполнение тика (~49,7 сут) или перезапуск МК.
        if dt < 0 or dt > 1000:
            gaps.append((a["t_ms"], b["t_ms"], dt))
    over = [r for r in rows
            if current_limit_ma and r["current_ma"] > current_limit_ma]
    return {
        "rows": len(rows), "bad": bad,
        "duration_s": (rows[-1]["t_ms"] - rows[0]["t_ms"]) / 1000.0,
        "current_max_ma": max(r["current_ma"] for r in rows),
        "current_avg_ma": sum(r["current_ma"] for r in rows) // len(rows),
        "temp_max_c": max(r["temp_c"] for r in rows),
        "voltage_min_mv": min(r["voltage_mv"] for r in rows),
        "faults": faults, "gaps": gaps, "over_limit": len(over),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv_file")
    ap.add_argument("--current-limit-ma", type=int, default=None)
    args = ap.parse_args()
    r = analyze(args.csv_file, args.current_limit_ma)
    if not r["rows"]:
        raise SystemExit(f"В логе нет числовых строк (мусора: {r['bad']})")
    print(f"Строк: {r['rows']}, мусорных: {r['bad']}, "
          f"длительность по тику МК: {r['duration_s']:.1f} с")
    print(f"Ток: макс {r['current_max_ma']} мА, средний "
          f"{r['current_avg_ma']} мА; температура макс {r['temp_max_c']} C; "
          f"напряжение мин {r['voltage_min_mv']} мВ")
    if args.current_limit_ma:
        print(f"Строк выше лимита {args.current_limit_ma} мА: "
              f"{r['over_limit']}")
    for fault in r["faults"]:
        print(f"FAULT t={fault['t_ms']} мс ток={fault['current_ma']} мА "
              f"темп={fault['temp_c']} C ошибка={fault['error']}")
    for t0, t1, dt in r["gaps"]:
        print(f"Разрыв/перезапуск: {t0} -> {t1} мс (dt={dt})")
    if not r["faults"] and not r["gaps"]:
        print("FAULT и разрывов нет.")


if __name__ == "__main__":
    main()
