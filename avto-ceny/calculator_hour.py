#!/usr/bin/env python3
"""Калькулятор себестоимости часа и сметы автоэлектрика.

Только арифметика по своим цифрам. Не налоговая и не юридическая консультация:
резерв на налоги и сборы задаёт сам пользователь по своей форме работы.

Примеры:
  python3 calculator_hour.py hour --input templates/raschot-chasa.csv
  python3 calculator_hour.py job --hours 2 --rate 50 --parts 100 \
      --parts-markup-percent 25 --consumables 10 --diagnostic-credit 40
"""

from __future__ import annotations

import argparse
import csv
import json
import sys


def read_input(path: str) -> dict[str, float]:
    values: dict[str, float] = {}
    with open(path, newline="", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            key = (row.get("key") or "").strip()
            if not key:
                continue
            try:
                values[key] = float(row["value"])
            except (KeyError, TypeError, ValueError) as exc:
                raise SystemExit(f"Плохая строка CSV для ключа {key!r}: {row}") from exc
    return values


def need(values: dict[str, float], key: str) -> float:
    if key not in values:
        raise SystemExit(f"В CSV нет обязательного ключа: {key}")
    return values[key]


def calc_hour(v: dict[str, float]) -> dict[str, float]:
    fixed_keys = [
        "rent_monthly",
        "utilities_monthly",
        "software_subscriptions_monthly",
        "communications_monthly",
        "accounting_monthly",
        "insurance_monthly",
        "other_fixed_monthly",
    ]
    fixed = sum(v.get(k, 0.0) for k in fixed_keys)
    tool_monthly = need(v, "tool_purchase_total") / need(v, "tool_life_months")
    monthly_need = (
        fixed
        + need(v, "desired_income_monthly")
        + v.get("taxes_fees_reserve_monthly", 0.0)
        + tool_monthly
        + v.get("consumables_monthly", 0.0)
    )
    billable_hours = (
        need(v, "working_days_month")
        * need(v, "hours_day")
        * need(v, "billable_ratio")
    )
    if billable_hours <= 0:
        raise SystemExit("Оплачиваемые часы должны быть больше нуля")
    break_even = monthly_need / billable_hours
    reserve_percent = v.get("warranty_and_development_percent", 0.0)
    recommended = break_even * (1.0 + reserve_percent / 100.0)
    return {
        "fixed_monthly": round(fixed, 2),
        "tool_amortization_monthly": round(tool_monthly, 2),
        "monthly_need": round(monthly_need, 2),
        "billable_hours_month": round(billable_hours, 2),
        "break_even_hour": round(break_even, 2),
        "recommended_hour": round(recommended, 2),
    }


def calc_job(args: argparse.Namespace) -> dict[str, float]:
    labor = args.hours * args.rate
    parts = args.parts * (1.0 + args.parts_markup_percent / 100.0)
    subtotal = labor + parts + args.consumables + args.travel
    total = subtotal * args.urgency_multiplier - args.diagnostic_credit
    return {
        "labor": round(labor, 2),
        "parts_with_markup": round(parts, 2),
        "consumables": round(args.consumables, 2),
        "travel": round(args.travel, 2),
        "subtotal_before_urgency_and_credit": round(subtotal, 2),
        "diagnostic_credit": round(args.diagnostic_credit, 2),
        "total": round(total, 2),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p_hour = sub.add_parser("hour", help="себестоимость и ставка часа")
    p_hour.add_argument("--input", required=True, help="CSV с ключами расчёта")

    p_job = sub.add_parser("job", help="смета одной работы")
    p_job.add_argument("--hours", type=float, required=True)
    p_job.add_argument("--rate", type=float, required=True, help="ставка часа")
    p_job.add_argument("--parts", type=float, default=0.0, help="запчасти по закупке")
    p_job.add_argument("--parts-markup-percent", type=float, default=0.0)
    p_job.add_argument("--consumables", type=float, default=0.0)
    p_job.add_argument("--travel", type=float, default=0.0)
    p_job.add_argument("--urgency-multiplier", type=float, default=1.0)
    p_job.add_argument("--diagnostic-credit", type=float, default=0.0)

    args = parser.parse_args()
    if args.command == "hour":
        result = calc_hour(read_input(args.input))
    else:
        result = calc_job(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
