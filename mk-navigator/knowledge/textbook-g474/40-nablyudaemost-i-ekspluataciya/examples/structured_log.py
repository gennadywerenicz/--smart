#!/usr/bin/env python3
"""Структурированный JSON-лог: запись, разбор, подсчёт ошибок.
Запуск: python3 structured_log.py --selftest
"""
import json, sys, time
from collections import Counter

def log_line(level, event, device=None, now=None, **fields):
    rec = {"ts": int(time.time()) if now is None else now,
           "level": level, "event": event}
    if device: rec["device"] = device
    rec.update(fields)
    return json.dumps(rec, ensure_ascii=False)

def parse(lines):
    out = []
    for line in lines:
        try:
            out.append(json.loads(line))
        except (ValueError, TypeError):
            continue  # битая строка не роняет разбор
    return out

def errors_by_device(records, since=0):
    return Counter(r.get("device", "?") for r in records
                   if r.get("level") in ("error", "critical") and r["ts"] >= since)

def selftest() -> int:
    lines = [
        log_line("info", "started", "SN-001", now=100),
        log_line("error", "sensor_timeout", "SN-001", now=110),
        log_line("error", "sensor_timeout", "SN-001", now=120),
        log_line("error", "disk_full", "SN-002", now=130),
        "это не json",
    ]
    recs = parse(lines)
    assert len(recs) == 4
    assert errors_by_device(recs) == {"SN-001": 2, "SN-002": 1}
    assert errors_by_device(recs, since=115) == {"SN-001": 1, "SN-002": 1}
    print("structured_log selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
