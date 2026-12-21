#!/usr/bin/env python3
"""Алерт с гистерезисом и задержкой: вкл > high, выкл < low,
условие должно держаться for_s секунд. Время подаётся снаружи (тест).
Запуск: python3 alert_hysteresis.py --selftest
"""
import sys

class Alert:
    def __init__(self, high, low, for_s):
        assert low < high
        self.high, self.low, self.for_s = high, low, for_s
        self.firing = False
        self.since = None
    def update(self, value, now):
        """Возвращает 'ALERT', 'RESOLVED' или None."""
        if not self.firing:
            if value > self.high:
                if self.since is None:
                    self.since = now
                if now - self.since >= self.for_s:
                    self.firing, self.since = True, None
                    return "ALERT"
            else:
                self.since = None
        elif value < self.low:
            self.firing = False
            return "RESOLVED"
        return None

def selftest() -> int:
    a = Alert(high=80, low=70, for_s=60)
    events = []
    # шум вокруг порога: короткие всплески не алертят
    for t, v in [(0, 85), (10, 75), (20, 86), (30, 74)]:
        events.append(a.update(v, t))
    assert events == [None] * 4
    # устойчивое превышение: один ALERT
    assert a.update(90, 100) is None
    assert a.update(91, 159) is None
    assert a.update(92, 160) == "ALERT"
    # между порогами состояние держится, повторных алертов нет
    assert a.update(75, 200) is None
    assert a.update(95, 300) is None
    assert a.update(69, 400) == "RESOLVED"
    print("alert_hysteresis selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
