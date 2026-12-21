#!/usr/bin/env python3
"""Конечный автомат A/B-обновления (модель, без записи на диск).

Состояния слота: confirmed (основной), pending (записан, ждёт загрузки),
trying (загрузились, ждём подтверждения здоровья), bad (откатили).
Подпись здесь — HMAC как учебная замена; в проде Ed25519 (модуль 39).
Запуск: python3 ab_update.py --selftest
"""
import hashlib
import hmac
import sys

MAX_TRIES = 3


def sign(key: bytes, image: bytes) -> str:
    return hmac.new(key, image, hashlib.sha256).hexdigest()


class ABUpdater:
    def __init__(self, key: bytes):
        self.key = key
        self.active = "A"          # подтверждённый слот
        self.pending = None        # слот с новым образом
        self.tries = 0
        self.versions = {"A": "1.0", "B": None}

    def write_update(self, image: bytes, signature: str, version: str) -> str:
        if not hmac.compare_digest(sign(self.key, image), signature):
            return "reject: bad signature"
        target = "B" if self.active == "A" else "A"
        self.versions[target] = version
        self.pending = target
        self.tries = 0
        return f"written to {target}"

    def boot(self) -> str:
        """Какой слот грузит загрузчик."""
        if self.pending is None:
            return self.active
        if self.tries >= MAX_TRIES:
            bad, self.pending = self.pending, None
            self.versions[bad] = None
            return self.active     # откат
        self.tries += 1
        return self.pending

    def confirm_health(self) -> str:
        if self.pending is None:
            return "nothing to confirm"
        self.active, self.pending = self.pending, None
        self.tries = 0
        return f"confirmed {self.active} v{self.versions[self.active]}"


def selftest() -> int:
    key = b"demo-key-change-me"
    up = ABUpdater(key)
    img = b"rootfs-2.0"
    # плохой образ не пишется
    assert up.write_update(img, "00" * 32, "2.0").startswith("reject")
    assert up.boot() == "A"
    # хороший: записали в B, загрузились, подтвердили
    assert up.write_update(img, sign(key, img), "2.0") == "written to B"
    assert up.boot() == "B"
    assert up.confirm_health() == "confirmed B v2.0"
    assert up.boot() == "B"
    # битый следующий: 3 попытки и откат в B
    img3 = b"rootfs-3.0-broken"
    assert up.write_update(img3, sign(key, img3), "3.0") == "written to A"
    assert [up.boot() for _ in range(MAX_TRIES)] == ["A"] * MAX_TRIES
    assert up.boot() == "B"        # откат сам, без человека
    assert up.versions["A"] is None
    print("ab_update selftest OK")
    return 0


if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
