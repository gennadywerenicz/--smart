#!/usr/bin/env python3
"""Проверка платы и экспорт производственных файлов через kicad-cli.

kicad-cli появился в KiCad 7; в Debian 12 KiCad 6.0, там этой команды нет —
ERC/DRC делают из GUI, а скрипт честно остановится. Синтаксис флагов
зависит от версии: сверяться с `kicad-cli ... --help` своей версии.

Порядок: ERC -> DRC -> BOM -> Gerber + drill + pos. Любая проверка красная —
экспорт не делается. Скрипт ничего не запускает при импорте.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path


def run(cmd: list[str], name: str, dry_run: bool = False) -> bool:
    print(f"--- {name}: {' '.join(cmd)}")
    if dry_run:
        return True
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.stdout.strip():
        print(proc.stdout.strip()[:2000])
    if proc.returncode != 0:
        print(f"!!! {name} не прошёл, код {proc.returncode}", file=sys.stderr)
        if proc.stderr.strip():
            print(proc.stderr.strip()[:2000], file=sys.stderr)
        return False
    print(f"{name}: OK")
    return True


def build(sch: Path, pcb: Path, out: Path, dry_run: bool = False) -> int:
    cli = shutil.which("kicad-cli")
    if cli is None and not dry_run:
        print("kicad-cli не найден. Нужен KiCad >= 7; в Debian 12 KiCad 6.0 "
              "без kicad-cli — проверки делать из GUI.", file=sys.stderr)
        return 2
    cli = cli or "kicad-cli"
    for p in (sch, pcb):
        if not p.exists() and not dry_run:
            print(f"нет файла: {p}", file=sys.stderr)
            return 2
    out.mkdir(parents=True, exist_ok=True)
    steps = [
        ([cli, "sch", "erc", "--exit-code-violations",
          "-o", str(out / "erc.rpt"), str(sch)], "ERC"),
        ([cli, "pcb", "drc", "--exit-code-violations",
          "-o", str(out / "drc.rpt"), str(pcb)], "DRC"),
        ([cli, "sch", "export", "bom", "-o", str(out / "bom.csv"), str(sch)], "BOM"),
        ([cli, "pcb", "export", "gerbers", "-o", str(out / "gerber"), str(pcb)], "Gerber"),
        ([cli, "pcb", "export", "drill", "-o", str(out / "gerber"), str(pcb)], "Drill"),
        ([cli, "pcb", "export", "pos", "-o", str(out / "pos.csv"), str(pcb)], "Pos"),
    ]
    for cmd, name in steps:
        if not run(cmd, name, dry_run=dry_run):
            print("Экспорт остановлен: сначала исправить проверку.", file=sys.stderr)
            return 1
    print("Проверки зелёные, файлы в", out)
    print("Перед заказом: открыть Gerber во вьюере, проверить BOM check_bom.py,")
    print("наличие/цены на дату, 3D и корпус. Первый заказ — образцы, не партия.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sch", default="hw/inverter.kicad_sch")
    parser.add_argument("--pcb", default="hw/inverter.kicad_pcb")
    parser.add_argument("--out", default="fab")
    parser.add_argument("--dry-run", action="store_true",
                        help="только показать команды")
    args = parser.parse_args(argv)
    return build(Path(args.sch), Path(args.pcb), Path(args.out),
                 dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
