#!/usr/bin/env python3
"""Очередь задач: at-least-once, повторы, dead-letter, идемпотентность.
Модель логики; в проде Redis Streams / RabbitMQ / MQTT QoS1 (файл 04).
Запуск: python3 work_queue.py --selftest
"""
import sys

class WorkQueue:
    def __init__(self, max_attempts=3):
        self.max_attempts = max_attempts
        self.pending = []      # (id, payload, attempts)
        self.dead = []
        self.done_ids = set()
    def put(self, job_id, payload):
        self.pending.append((job_id, payload, 0))
    def run_once(self, handler):
        """Берёт одну задачу. handler(payload) -> True успех."""
        if not self.pending:
            return "empty"
        job_id, payload, attempts = self.pending.pop(0)
        if job_id in self.done_ids:
            return "duplicate-skipped"     # идемпотентность по id
        if handler(payload):
            self.done_ids.add(job_id)
            return "done"
        attempts += 1
        if attempts >= self.max_attempts:
            self.dead.append((job_id, payload, attempts))
            return "dead"
        self.pending.append((job_id, payload, attempts))  # повтор позже
        return "retry"

def selftest() -> int:
    q = WorkQueue(max_attempts=3)
    q.put("job-1", "ok"); q.put("job-1", "ok")   # дубль доставки
    q.put("job-2", "poison")
    handler = lambda p: p == "ok"
    results = [q.run_once(handler) for _ in range(6)]
    assert results[0] == "done"
    assert "duplicate-skipped" in results
    assert q.dead and q.dead[0][0] == "job-2"    # ядовитая ушла в dead-letter
    assert q.run_once(handler) == "empty"
    print("work_queue selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
