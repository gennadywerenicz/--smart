#!/usr/bin/env python3
"""Проверка архива сдачи проекта: состав и контрольные суммы.

Архив считается готовым только после проверки распаковкой и сборкой из
него в чистой папке; этот скрипт проверяет состав и SHA256SUMS.
"""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path

REQUIRED = ("README.md", "bom.csv", "SHA256SUMS")
REQUIRED_DIRS = ("gerber", "release")
RECOMMENDED = ("LICENSE", "VERSION")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_delivery(root: str | Path) -> tuple[list[str], list[str]]:
    root = Path(root)
    errors: list[str] = []
    warnings: list[str] = []
    if not root.is_dir():
        return [f"нет папки архива: {root}"], warnings
    for name in REQUIRED:
        if not (root / name).is_file():
            errors.append(f"нет файла {name}")
    for name in REQUIRED_DIRS:
        d = root / name
        if not d.is_dir() or not any(d.iterdir()):
            errors.append(f"нет файлов в папке {name}/")
    for name in RECOMMENDED:
        if not (root / name).is_file():
            warnings.append(f"нет {name} (рекомендуется)")
    if not list(root.glob("*.kicad_sch")) and not list(root.glob("hw/*.kicad_sch")):
        warnings.append("нет схемы KiCad в архиве: исходники важнее одного .bin")
    sums = root / "SHA256SUMS"
    if sums.is_file():
        for line in sums.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(None, 1)
            if len(parts) != 2:
                errors.append(f"плохая строка SHA256SUMS: {line!r}")
                continue
            expected, rel = parts[0].lower(), parts[1].lstrip("*").strip()
            target = root / rel
            if not target.is_file():
                errors.append(f"в SHA256SUMS есть, на диске нет: {rel}")
            elif sha256(target) != expected:
                errors.append(f"сумма не сходится: {rel}")
    return errors, warnings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", nargs="?", default="archive/v1.0")
    args = parser.parse_args(argv)
    errors, warnings = check_delivery(args.archive)
    for e in errors:
        print("ОШИБКА:", e)
    for w in warnings:
        print("Предупреждение:", w)
    print("Архив полон по составу" if not errors else "Архив не полон")
    print("Дальше: распаковать в чистую папку и собрать только по README.")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
