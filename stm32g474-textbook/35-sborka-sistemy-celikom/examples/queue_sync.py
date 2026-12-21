#!/usr/bin/env python3
"""Очередь на устройстве: приоритеты, backoff, удаление только после ACK.

Модель для переноса на узел (ESP32/STM32): та же логика, очередь во флеше.
Чистый Python (stdlib). Запуск: python3 queue_sync.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import random
import sys

ALARM, TELEMETRY = 0, 1  # меньшее число = выше приоритет


class DeviceQueue:
    def __init__(self, capacity=288):
        self.capacity = capacity
        self.items = []          # dict: msg_id, kind, payload
        self.dropped_telemetry = 0

    def push(self, msg_id, kind, payload):
        if len(self.items) >= self.capacity:
            # переполнение: выбрасываем самую старую телеметрию, не тревогу
            idx = next((i for i, it in enumerate(self.items)
                        if it["kind"] == TELEMETRY), None)
            if idx is None:
                return False     # одни тревоги: честный отказ, не молчаливая потеря
            del self.items[idx]
            self.dropped_telemetry += 1
        self.items.append({"msg_id": msg_id, "kind": kind, "payload": payload})
        return True

    def next_batch(self, limit=10):
        """Тревоги первыми, внутри класса — по msg_id (порядок узла)."""
        ordered = sorted(self.items, key=lambda it: (it["kind"], it["msg_id"]))
        return ordered[:limit]

    def ack(self, msg_ids):
        """Удаление только после ACK базы 'записано'."""
        ids = set(msg_ids)
        self.items = [it for it in self.items if it["msg_id"] not in ids]


def backoff_delay(attempt, base=60, cap=1800, rng=None):
    """Пауза повтора, секунды: 60,120,240,... до cap, разброс +-30%.
    Разброс нужен, чтобы парк после подъёма сервера не ринулся одновременно."""
    delay = min(cap, base * (2 ** attempt))
    rng = rng or random
    return delay * rng.uniform(0.7, 1.3)


def selftest():
    q = DeviceQueue(capacity=5)
    for i in range(5):
        assert q.push(i, TELEMETRY, {"soil_pct": 40 + i})
    # переполнение телеметрией: самая старая выброшена, счётчик честный
    assert q.push(5, TELEMETRY, {"soil_pct": 45})
    assert q.dropped_telemetry == 1
    assert [it["msg_id"] for it in q.next_batch()] == [1, 2, 3, 4, 5]
    # тревога вытесняет телеметрию и идёт первой
    assert q.push(6, ALARM, {"alarm": "dry"})
    assert q.next_batch(1)[0]["msg_id"] == 6
    assert q.dropped_telemetry == 2
    # без ACK ничего не удаляется; ACK удаляет ровно подтверждённое
    q.ack([6, 3])
    assert sorted(it["msg_id"] for it in q.items) == [2, 4, 5]
    # очередь из одних тревог переполнена -> отказ, а не потеря тревоги
    q2 = DeviceQueue(capacity=2)
    assert q2.push(1, ALARM, {}) and q2.push(2, ALARM, {})
    assert not q2.push(3, ALARM, {})
    # backoff растёт и упирается в потолок (с фиксированным rng)
    class Fixed:
        @staticmethod
        def uniform(a, b):
            return 1.0
    assert [backoff_delay(i, rng=Fixed) for i in range(4)] == [60, 120, 240, 480]
    assert backoff_delay(20, rng=Fixed) == 1800
    print("queue_sync selftest OK")
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
