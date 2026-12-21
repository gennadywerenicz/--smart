#!/usr/bin/env python3
"""Жизненный цикл идентичности устройства (автомат состояний).

unprovisioned -> claimed -> active -> revoked; revoked обратно не ходит,
новое устройство получает новый серийник и сертификат.
Запуск: python3 provisioning.py --selftest
"""
import sys

TRANSITIONS = {
    "unprovisioned": {"claim": "claimed"},
    "claimed": {"activate": "active", "revoke": "revoked"},
    "active": {"revoke": "revoked", "renew": "active"},
    "revoked": {},
}

class Device:
    def __init__(self, serial: str):
        self.serial = serial
        self.state = "unprovisioned"
    def do(self, event: str) -> str:
        nxt = TRANSITIONS[self.state].get(event)
        if nxt is None:
            raise ValueError(f"{self.state} + {event}: запрещено")
        self.state = nxt
        return self.state
    def may_connect(self) -> bool:
        return self.state == "active"

def selftest() -> int:
    d = Device("SN-001")
    assert not d.may_connect()
    d.do("claim"); assert not d.may_connect()
    d.do("activate"); assert d.may_connect()
    d.do("renew"); assert d.may_connect()
    d.do("revoke"); assert not d.may_connect()
    for ev in ("activate", "claim", "renew"):
        try:
            d.do(ev); raise AssertionError(ev)
        except ValueError:
            pass
    print("provisioning selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
