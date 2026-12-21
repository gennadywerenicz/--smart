#!/usr/bin/env python3
"""JWT HS256 на чистом stdlib: учебная модель, не библиотека для прода.

Главное: алгоритм фиксирует проверяющий, exp обязателен, подпись
сравнивается compare_digest. В проде бери готовую библиотеку и RS256/EdDSA.
Запуск: python3 jwt_hs256.py --selftest
"""
import base64, hashlib, hmac, json, sys, time

def b64u(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

def b64u_dec(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))

def issue(secret: bytes, claims: dict, ttl_s: int, now=None) -> str:
    now = int(time.time()) if now is None else now
    header = {"alg": "HS256", "typ": "JWT"}
    payload = dict(claims, iat=now, exp=now + ttl_s)
    signing = b64u(json.dumps(header).encode()) + "." + b64u(json.dumps(payload).encode())
    sig = hmac.new(secret, signing.encode(), hashlib.sha256).digest()
    return signing + "." + b64u(sig)

def verify(secret: bytes, token: str, now=None):
    """Возвращает claims или None. alg из токена НЕ доверяем."""
    now = int(time.time()) if now is None else now
    try:
        h, p, s = token.split(".")
        header = json.loads(b64u_dec(h))
        if header.get("alg") != "HS256":
            return None
        expect = hmac.new(secret, f"{h}.{p}".encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(expect, b64u_dec(s)):
            return None
        claims = json.loads(b64u_dec(p))
        if claims.get("exp", 0) <= now:
            return None
        return claims
    except Exception:
        return None

def selftest() -> int:
    secret = b"demo-secret"
    tok = issue(secret, {"sub": "hen", "role": "operator"}, 900, now=1000)
    assert verify(secret, tok, now=1500)["role"] == "operator"
    assert verify(secret, tok, now=2000) is None          # истёк
    assert verify(b"wrong", tok, now=1500) is None        # чужой секрет
    h, p, s = tok.split(".")
    none_tok = b64u(b'{"alg":"none","typ":"JWT"}') + "." + p + "."
    assert verify(secret, none_tok, now=1500) is None     # alg=none
    tampered = h + "." + b64u(b'{"sub":"hen","role":"admin","exp":9999}') + "." + s
    assert verify(secret, tampered, now=1500) is None     # подмена payload
    print("jwt_hs256 selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
