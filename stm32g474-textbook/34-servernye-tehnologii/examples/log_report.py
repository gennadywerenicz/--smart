#!/usr/bin/env python3
"""Разбор nginx access.log (combined): коды, топ путей и IP, доля 5xx.

Использование: log_report.py /var/log/nginx/myapp.access.log
Проверка без файла: log_report.py --selftest
Идея: Геннадий Веренич, реализация: Muse.
"""
import re
import sys
from collections import Counter

LINE = re.compile(
    r'^(?P<ip>\S+) \S+ \S+ \[[^\]]+\] "(?P<method>\S+) (?P<path>\S+)'
    r'[^"]*" (?P<code>\d{3}) (?P<bytes>\d+|-)')


def parse(lines):
    codes, paths, ips = Counter(), Counter(), Counter()
    total = bad = 0
    for line in lines:
        m = LINE.match(line)
        if not m:
            bad += 1
            continue
        total += 1
        codes[m.group("code")] += 1
        paths[m.group("path").split("?")[0]] += 1
        ips[m.group("ip")] += 1
    return total, bad, codes, paths, ips


def report(lines):
    total, bad, codes, paths, ips = parse(lines)
    out = [f"строк разобрано: {total}, не по формату: {bad}"]
    out.append("коды: " + ", ".join(
        f"{c}={n}" for c, n in sorted(codes.items())))
    err5 = sum(n for c, n in codes.items() if c.startswith("5"))
    if total:
        out.append(f"доля 5xx: {err5} ({100.0 * err5 / total:.1f}%)")
    out.append("топ путей: " + ", ".join(
        f"{p}={n}" for p, n in paths.most_common(5)))
    out.append("топ IP: " + ", ".join(
        f"{i}={n}" for i, n in ips.most_common(5)))
    return "\n".join(out)


SAMPLE = [
    '192.168.1.10 - - [21/Dec/2026:10:00:01 +0100] "GET / HTTP/1.1" 200 512 "-" "curl"',
    '192.168.1.10 - - [21/Dec/2026:10:00:02 +0100] "GET /api/time HTTP/1.1" 200 64 "-" "curl"',
    '10.0.0.5 - - [21/Dec/2026:10:00:03 +0100] "GET /.env HTTP/1.1" 404 153 "-" "scanner"',
    '192.168.1.10 - - [21/Dec/2026:10:00:04 +0100] "GET /api/time HTTP/1.1" 502 157 "-" "curl"',
    'мусор не по формату',
]


def selftest():
    text = report(SAMPLE)
    checks = [
        ("4 строки разобрано", "разобрано: 4" in text),
        ("1 строка мусор", "не по формату: 1" in text),
        ("коды 200=2", "200=2" in text),
        ("5xx доля 25%", "25.0%" in text),
        ("топ путь /api/time=2", "/api/time=2" in text),
    ]
    ok = all(v for _, v in checks)
    for name, v in checks:
        print(("OK  " if v else "FAIL"), name)
    print(text)
    print("selftest:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--selftest":
        sys.exit(selftest())
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    with open(sys.argv[1], encoding="utf-8", errors="replace") as f:
        print(report(f))
