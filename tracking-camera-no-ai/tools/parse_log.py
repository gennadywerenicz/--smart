"""Разбор лога следящей камеры из UART: строки вида
TRACK cx=92 cy=61 area=140 pan=4 tilt=-1
Использование: python3 parse_log.py log.txt
Печатает число кадров трекинга и диапазоны центроида и углов.
"""
import re
import sys

PATTERN = re.compile(
    r"TRACK cx=(-?\d+) cy=(-?\d+) area=(\d+) pan=(-?\d+) tilt=(-?\d+)"
)


def parse(text):
    rows = []
    for match in PATTERN.finditer(text):
        cx, cy, area, pan, tilt = (int(v) for v in match.groups())
        rows.append({"cx": cx, "cy": cy, "area": area, "pan": pan, "tilt": tilt})
    return rows


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    with open(sys.argv[1], encoding="utf-8", errors="replace") as fh:
        rows = parse(fh.read())
    if not rows:
        print("строк TRACK не найдено: камера не захватила цель или лог пуст")
        return 1
    for key in ("cx", "cy", "area", "pan", "tilt"):
        values = [r[key] for r in rows]
        print(f"{key}: min={min(values)} max={max(values)}")
    print(f"кадров трекинга в логе: {len(rows)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
