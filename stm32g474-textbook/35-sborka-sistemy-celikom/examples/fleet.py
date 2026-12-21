#!/usr/bin/env python3
"""Обновление парка волнами и критерий остановки волны.

Реестр узлов -> план волн; результаты волны -> продолжать или стоп.
Чистый Python (stdlib). Запуск: python3 fleet.py --selftest
Идея: Геннадий Веренич · Реализация: Muse
"""
import sys


def plan_waves(nodes, first_wave_frac=0.1):
    """nodes: список dict с device_id, site, fw. Волна 1 ~10% (минимум 1),
    дальше по объектам (site), чтобы один объект не умирал целиком от бага
    и было с чем сравнивать."""
    if not nodes:
        return []
    ordered = sorted(nodes, key=lambda n: (n["site"], n["device_id"]))
    first_n = max(1, round(len(ordered) * first_wave_frac))
    waves = [ordered[:first_n]]
    rest = ordered[first_n:]
    by_site = {}
    for n in rest:
        by_site.setdefault(n["site"], []).append(n)
    waves.extend(by_site[s] for s in sorted(by_site))
    return waves


def wave_verdict(results, max_silent_frac=0.0, max_error_frac=0.05):
    """results: список dict {device_id, came_back: bool, errors: int}.
    Автоматика останавливает волну; продолжить разрешает человек."""
    if not results:
        return {"continue": False, "reason": "empty wave"}
    silent = [r for r in results if not r["came_back"]]
    errored = [r for r in results if r.get("errors", 0) > 0]
    if len(silent) / len(results) > max_silent_frac:
        return {"continue": False,
                "reason": f"silent after update: {[r['device_id'] for r in silent]}"}
    if len(errored) / len(results) > max_error_frac:
        return {"continue": False,
                "reason": f"errors in {len(errored)}/{len(results)} nodes"}
    return {"continue": True, "reason": "wave clean"}


def selftest():
    nodes = [{"device_id": f"n{i:02d}", "site": f"site-{i % 3}", "fw": "1.3"}
             for i in range(30)]
    waves = plan_waves(nodes)
    assert len(waves[0]) == 3, waves[0]              # волна 1 = 10%
    assert sum(len(w) for w in waves) == 30          # никто не потерян
    assert len({n["device_id"] for w in waves for n in w}) == 30
    # чистая волна -> дальше
    ok = [{"device_id": "n00", "came_back": True, "errors": 0}]
    assert wave_verdict(ok)["continue"]
    # один молчащий узел останавливает волну
    bad = ok + [{"device_id": "n01", "came_back": False, "errors": 0}]
    v = wave_verdict(bad)
    assert not v["continue"] and "n01" in v["reason"], v
    # массовые ошибки останавливают даже без молчащих
    err = [{"device_id": f"n{i}", "came_back": True, "errors": 3}
           for i in range(10)]
    assert not wave_verdict(err)["continue"]
    print("fleet selftest OK, waves:", [len(w) for w in waves])
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    print(__doc__)
