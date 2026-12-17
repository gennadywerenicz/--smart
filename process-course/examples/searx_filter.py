#!/usr/bin/env python3
"""Поиск через свой SearXNG с кэшем и отказом на очевидных секретах.

Фильтр — не защита: он ловит только вставку секрета в запрос по ошибке.
Слово «пароль» в вопросе («как хранить пароль в прошивке») не блокируется.
Запросы не логируются этим скриптом, но кэш на диске содержит запросы и
результаты: папку кэша не коммитят и чистят вместе с логами.
Свой SearXNG виден поисковым движкам с IP кружка — это не анонимность.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import time
from pathlib import Path

SEARX_URL = os.environ.get("SEARX_URL", "http://127.0.0.1:8080/search")
CACHE_DIR = Path(os.environ.get("SEARX_CACHE", "cache_searx"))
CACHE_TTL_S = 3600

_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_\-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|"
    r"(?i:\b(password|passwd|api[_-]?key|secret|token)\s*[:=]\s*\S+)|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)")


class SecretInQuery(ValueError):
    pass


def check_query(query: str) -> str:
    q = " ".join(query.split())
    if not q:
        raise ValueError("пустой запрос")
    if _SECRET_RE.search(q):
        raise SecretInQuery("в запросе похож на секрет фрагмент: поиск отменён")
    return q


def _cache_path(query: str) -> Path:
    key = hashlib.sha256(query.lower().encode()).hexdigest()
    return CACHE_DIR / f"{key}.json"


def searx_search(query: str, use_cache: bool = True, timeout: float = 10.0,
                 session=None) -> dict:
    """Вернуть JSON-ответ SearXNG. Для цен/наличия use_cache=False."""
    q = check_query(query)
    path = _cache_path(q)
    if use_cache and path.exists() and time.time() - path.stat().st_mtime < CACHE_TTL_S:
        return json.loads(path.read_text(encoding="utf-8"))
    if session is None:
        import requests  # зависимость только для реального поиска
        session = requests
    resp = session.get(SEARX_URL, params={"q": q, "format": "json"},
                       timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    if use_cache:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        tmp.replace(path)
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query")
    parser.add_argument("--no-cache", action="store_true",
                        help="свежий поиск: цены, наличие, критичные баги")
    args = parser.parse_args(argv)
    try:
        data = searx_search(args.query, use_cache=not args.no_cache)
    except SecretInQuery as e:
        print("Стоп:", e)
        return 2
    for r in data.get("results", [])[:10]:
        print("-", r.get("title", ""), r.get("url", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
