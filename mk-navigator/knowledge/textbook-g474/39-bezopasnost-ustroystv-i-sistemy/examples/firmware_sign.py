#!/usr/bin/env python3
"""Подпись образа и anti-rollback (модель на HMAC).

В проде подпись асимметричная (Ed25519): приватный ключ только у
собирающего, в устройстве публичный. HMAC здесь лишь показывает логику
проверок: подпись, версия, откат.
Запуск: python3 firmware_sign.py --selftest
"""
import hashlib, hmac, struct, sys

def make_image(key: bytes, version: int, payload: bytes) -> bytes:
    header = struct.pack("<4sI", b"FW01", version)
    sig = hmac.new(key, header + payload, hashlib.sha256).digest()
    return header + payload + sig

def check_image(key: bytes, image: bytes, min_version: int):
    """Возвращает (ok, причина, версия)."""
    if len(image) < 8 + 32 or image[:4] != b"FW01":
        return False, "bad format", None
    version = struct.unpack("<I", image[4:8])[0]
    body, sig = image[:-32], image[-32:]
    expect = hmac.new(key, body, hashlib.sha256).digest()
    if not hmac.compare_digest(expect, sig):
        return False, "bad signature", version
    if version < min_version:
        return False, "rollback denied", version
    return True, "ok", version

def selftest() -> int:
    key = b"signing-key-demo"
    img = make_image(key, 5, b"firmware-bytes")
    assert check_image(key, img, 5) == (True, "ok", 5)
    broken = bytearray(img); broken[10] ^= 1
    assert check_image(key, bytes(broken), 5)[1] == "bad signature"
    old = make_image(key, 4, b"old-but-signed")
    assert check_image(key, old, 5)[1] == "rollback denied"
    assert check_image(b"other-key", img, 5)[1] == "bad signature"
    print("firmware_sign selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
