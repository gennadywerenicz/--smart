#!/usr/bin/env python3
"""Маскирование очевидных секретов перед отправкой текста наружу.

Это последний рубеж, а не гарантия: регулярные выражения не найдут секрет,
записанный необычно. Перед отправкой текст всё равно читают глазами.
IP-адреса по умолчанию не маскируются: локальный адрес сам по себе обычно
не секрет, а его замена ломает диагностику. Для маскировки есть --mask-ip.
"""
from __future__ import annotations

import argparse
import re
import sys

MASK = "***"

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Приватный ключ целиком.
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.S),
     "-----BEGIN PRIVATE KEY-----***-----END PRIVATE KEY-----"),
    # Authorization: Bearer ...
    (re.compile(r"(?i)(authorization\s*:\s*bearer\s+)[A-Za-z0-9._\-+/=]+"), r"\1" + MASK),
    # Известные форматы токенов.
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}\b"), "sk-" + MASK),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b"), "ghp_" + MASK),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), MASK),
    # Учётные данные в URL: https://user:pass@host
    (re.compile(r"(://[^/\s:@]+:)[^/\s@]+(@)"), r"\1" + MASK + r"\2"),
    # Присваивания: password = "...", api_key: '...', #define TOKEN ...
    (re.compile(
        r"(?i)\b(password|passwd|pwd|api[_-]?key|secret|token|access[_-]?key)\b"
        r"(\s*[:=]\s*)([\"'])(?:(?!\3).)*\3"),
     r"\1\2\3" + MASK + r"\3"),
    (re.compile(
        r"(?i)(#define\s+\w*(?:PASSWORD|PASSWD|API_KEY|SECRET|TOKEN)\w*\s+)"
        r"(?:\"[^\"]*\"|\S+)"),
     r"\1" + MASK),
    (re.compile(
        r"(?i)\b(password|passwd|api[_-]?key|secret|token)\b(\s*[:=]\s*)"
        r"(?![\"'])([^\s,;]+)"),
     r"\1\2" + MASK),
]

_IP = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")


def clean_secrets(text: str, mask_ip: bool = False) -> str:
    """Вернуть копию текста с замаскированными очевидными секретами."""
    out = text
    for pattern, repl in _PATTERNS:
        out = pattern.sub(repl, out)
    if mask_ip:
        out = _IP.sub("***.***.***.***", out)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="файл; без него читается stdin")
    parser.add_argument("--mask-ip", action="store_true",
                        help="маскировать и IP-адреса")
    args = parser.parse_args(argv)
    if args.file:
        with open(args.file, encoding="utf-8", errors="replace") as f:
            text = f.read()
    else:
        text = sys.stdin.read()
    sys.stdout.write(clean_secrets(text, mask_ip=args.mask_ip))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
