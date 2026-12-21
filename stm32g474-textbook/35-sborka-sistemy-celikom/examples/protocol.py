#!/usr/bin/env python3
"""Конверт сообщения, совместимость версий, идемпотентный приёмник.

Чистый Python (stdlib). Запуск: python3 protocol.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import json
import sys

SUPPORTED_MAJOR = 1
SUPPORTED_MINOR_MAX = 2  # база понимает proto 1.0 .. 1.2


def make_message(device_id, msg_id, msg_type, payload, ts, proto="1.2",
                 time_quality="synced"):
    return {
        "proto": proto,
        "device_id": device_id,
        "msg_id": msg_id,
        "type": msg_type,
        "ts": ts,                      # время события (UTC, epoch)
        "time_quality": time_quality,  # synced|estimated|unsynced
        "payload": payload,
    }


def compatible(proto):
    """(ok, причина). Major чужой -> отказ; minor новее базы -> отказ,
    minor старше -> ок (новые поля просто отсутствуют)."""
    try:
        major, minor = (int(x) for x in str(proto).split("."))
    except ValueError:
        return False, f"bad proto format: {proto!r}"
    if major != SUPPORTED_MAJOR:
        return False, f"unsupported major {major}, need {SUPPORTED_MAJOR}"
    if minor > SUPPORTED_MINOR_MAX:
        return False, f"proto 1.{minor} newer than base 1.{SUPPORTED_MINOR_MAX}"
    return True, "ok"


def validate(msg):
    """Проверка конверта. Возвращает список ошибок (пустой = годен)."""
    errors = []
    for field in ("proto", "device_id", "msg_id", "type", "ts", "payload"):
        if field not in msg:
            errors.append(f"missing field {field}")
    if errors:
        return errors
    ok, why = compatible(msg["proto"])
    if not ok:
        errors.append(why)
    if msg.get("time_quality", "synced") not in ("synced", "estimated", "unsynced"):
        errors.append("bad time_quality")
    if not isinstance(msg["msg_id"], int) or msg["msg_id"] < 0:
        errors.append("msg_id must be non-negative int (monotonic counter)")
    return errors


class IdempotentReceiver:
    """Приёмник базы: дубль по (device_id, msg_id) не пишется второй раз,
    но ACK возвращается снова, иначе узел повторяет вечно."""

    def __init__(self):
        self.seen = set()
        self.stored = []
        self.stats = {"accepted": 0, "duplicates": 0, "rejected": 0}

    def receive(self, msg, received_ts):
        errors = validate(msg)
        if errors:
            self.stats["rejected"] += 1
            return {"ack": False, "errors": errors}
        key = (msg["device_id"], msg["msg_id"])
        if key in self.seen:
            self.stats["duplicates"] += 1
            return {"ack": True, "duplicate": True}
        self.seen.add(key)
        record = dict(msg)
        record["received_ts"] = received_ts  # время приёма != время события
        self.stored.append(record)
        self.stats["accepted"] += 1
        return {"ack": True, "duplicate": False}


def selftest():
    rx = IdempotentReceiver()
    m = make_message("node-07", 101, "telemetry",
                     {"soil_pct": 41, "temp_c_x10": 235, "battery_mv": 3910},
                     ts=1_700_000_000)
    # одно сообщение трижды (ACK терялся): одна запись, три ACK
    acks = [rx.receive(json.loads(json.dumps(m)), 1_700_000_060) for _ in range(3)]
    assert all(a["ack"] for a in acks), acks
    assert len(rx.stored) == 1 and rx.stats["duplicates"] == 2, rx.stats
    # старая minor-версия принимается (нет battery_mv -> честный null у читателя)
    old = make_message("node-07", 102, "telemetry", {"soil_pct": 40},
                       ts=1_700_000_900, proto="1.0")
    assert rx.receive(old, 1_700_000_960)["ack"]
    assert rx.stored[-1]["payload"].get("battery_mv") is None
    # чужой major отклоняется явно и не попадает в хранилище
    future = make_message("node-07", 103, "telemetry", {}, ts=1, proto="2.0")
    res = rx.receive(future, 2)
    assert not res["ack"] and len(rx.stored) == 2, res
    # битый конверт отклоняется со списком ошибок
    assert validate({"proto": "1.2"}) != []
    # время события не переписано временем приёма
    assert rx.stored[0]["ts"] == 1_700_000_000
    assert rx.stored[0]["received_ts"] == 1_700_000_060
    print("protocol selftest OK", rx.stats)
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
