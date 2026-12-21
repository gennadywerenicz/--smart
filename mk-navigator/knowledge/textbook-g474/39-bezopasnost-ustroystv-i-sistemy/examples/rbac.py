#!/usr/bin/env python3
"""RBAC: роли и права. Проверка на сервере на каждый запрос.
Запуск: python3 rbac.py --selftest
"""
import sys

RIGHTS = {
    "viewer":    {"view"},
    "operator":  {"view", "control"},
    "installer": {"view", "control", "setup"},
    "admin":     {"view", "control", "setup", "users"},
}

def allowed(roles, action: str) -> bool:
    return any(action in RIGHTS.get(r, set()) for r in roles)

def selftest() -> int:
    assert allowed(["viewer"], "view")
    assert not allowed(["viewer"], "control")      # спрятанная кнопка не защита
    assert allowed(["operator"], "control")
    assert not allowed(["operator"], "users")
    assert allowed(["viewer", "admin"], "users")   # роли складываются
    assert not allowed([], "view")
    assert not allowed(["unknown-role"], "view")
    print("rbac selftest OK")
    return 0

if __name__ == "__main__":
    sys.exit(selftest() if "--selftest" in sys.argv else print(__doc__) or 0)
