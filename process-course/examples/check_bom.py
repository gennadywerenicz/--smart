#!/usr/bin/env python3
"""Проверка BOM (CSV из KiCad или ручная таблица) перед заказом.

Проверяются полнота полей, а не наличие в магазине: наличие и цену
проверяют руками на дату заказа и записывают в колонки Stock/Price/Date.
Колонки распознаются по нескольким именам (англ./рус.).
"""
from __future__ import annotations

import argparse
import csv
import sys
from dataclasses import dataclass, field
from pathlib import Path

ALIASES = {
    "designator": ("designator", "reference", "ref", "поз", "обозначение"),
    "value": ("value", "номинал", "значение"),
    "footprint": ("footprint", "корпус", "посадочное место"),
    "mpn": ("mpn", "part number", "manufacturer part", "артикул производителя"),
    "supplier": ("lcsc", "supplier part", "код поставщика"),
    "qty": ("qty", "quantity", "кол-во", "количество"),
    "stock": ("stock", "наличие"),
    "price": ("price", "цена"),
    "date": ("date", "дата проверки"),
    "substitute": ("substitute", "замена", "аналог"),
}


@dataclass
class BomReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    rows: int = 0

    @property
    def ok(self) -> bool:
        return not self.errors


def _norm(name: str) -> str:
    return name.strip().lower().lstrip("\ufeff")


def check_bom(path: str | Path) -> BomReport:
    report = BomReport()
    with open(path, newline="", encoding="utf-8-sig") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        reader = csv.DictReader(f, dialect=dialect)
        if not reader.fieldnames:
            report.errors.append("BOM пуст или без заголовка")
            return report
        colmap: dict[str, str] = {}
        for raw in reader.fieldnames:
            n = _norm(raw)
            for key, names in ALIASES.items():
                if n in names and key not in colmap:
                    colmap[key] = raw
        for required in ("designator", "value", "footprint"):
            if required not in colmap:
                report.errors.append(f"нет колонки {required}")
        if "mpn" not in colmap and "supplier" not in colmap:
            report.errors.append("нет ни MPN, ни кода поставщика: деталь не заказать однозначно")
        for i, row in enumerate(reader, start=2):
            if not any((v or "").strip() for v in row.values()):
                continue
            report.rows += 1

            def get(key: str) -> str:
                col = colmap.get(key)
                return (row.get(col) or "").strip() if col else ""

            ref = get("designator") or f"строка {i}"
            for required in ("designator", "value", "footprint"):
                if required in colmap and not get(required):
                    report.errors.append(f"{ref}: пустое поле {required}")
            if not get("mpn") and not get("supplier"):
                report.warnings.append(f"{ref}: нет MPN/кода поставщика")
            qty = get("qty")
            if qty:
                try:
                    if int(float(qty.replace(",", "."))) <= 0:
                        report.errors.append(f"{ref}: количество <= 0")
                except ValueError:
                    report.errors.append(f"{ref}: количество не число: {qty!r}")
            if "stock" in colmap and not get("stock"):
                report.warnings.append(f"{ref}: наличие не проверено")
            if "price" in colmap and not get("price"):
                report.warnings.append(f"{ref}: цена не записана")
            if ("stock" in colmap or "price" in colmap) and not get("date"):
                report.warnings.append(f"{ref}: нет даты проверки наличия/цены")
    if report.rows == 0:
        report.errors.append("в BOM нет позиций")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bom", help="путь к bom.csv")
    parser.add_argument("--strict", action="store_true",
                        help="предупреждения тоже считать ошибкой")
    args = parser.parse_args(argv)
    report = check_bom(args.bom)
    for e in report.errors:
        print("ОШИБКА:", e)
    for w in report.warnings:
        print("Предупреждение:", w)
    print(f"Позиций: {report.rows}; ошибок: {len(report.errors)}; "
          f"предупреждений: {len(report.warnings)}")
    if report.errors or (args.strict and report.warnings):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
