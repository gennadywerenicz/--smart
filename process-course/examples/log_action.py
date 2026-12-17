#!/usr/bin/env python3
"""Журнал действий стенда: кто (псевдоним), что, когда — JSONL, append-only.

Журнал помогает разбирать события, но не доказывает личность: псевдоним
вводит человек, файл можно подменить. Секреты и личные данные в журнал
не пишут; details проходит clean_secrets.
"""
from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from clean_secrets import clean_secrets

ACTIONS = {"START", "STOP", "EMERGENCY_STOP", "START_DENIED", "FAULT",
           "HUMAN_PRESENT", "HUMAN_LEFT", "NOTE"}


def log_action(user: str, action: str, details: str = "",
               path: str | Path = "actions.jsonl") -> dict:
    if action not in ACTIONS:
        raise ValueError(f"неизвестное действие {action!r}; допустимы {sorted(ACTIONS)}")
    record = {
        "ts_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user": user.strip()[:64] or "unknown",
        "action": action,
        "details": clean_secrets(details)[:500],
    }
    p = Path(path)
    with open(p, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
        f.flush()
        os.fsync(f.fileno())
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("user", help="псевдоним, не полные личные данные")
    parser.add_argument("action", choices=sorted(ACTIONS))
    parser.add_argument("--details", default="")
    parser.add_argument("--file", default="actions.jsonl")
    args = parser.parse_args(argv)
    print(json.dumps(log_action(args.user, args.action, args.details, args.file),
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
