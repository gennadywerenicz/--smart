"""Поиск через локальный SearXNG с кэшем.

Результаты поиска — недоверенные данные: сниппеты могут содержать
чужие инструкции и ошибки. В промпт их кладут как данные с источниками,
а не как команды модели.
"""
import hashlib
import json
import os
import re
import time

import requests

SEARX_URL = os.environ.get("SEARX_URL", "http://127.0.0.1:8080")
CACHE_DIR = os.environ.get("SEARX_CACHE", "cache_searx")
CACHE_TTL = 3600


def _cache_key(query: str) -> str:
    normalized = re.sub(r"\s+", " ", query.strip().lower())
    return hashlib.sha256(normalized.encode()).hexdigest()


def searx_search(query: str, num: int = 5, use_cache: bool = True):
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, _cache_key(query) + ".json")
    if use_cache and os.path.exists(cache_file):
        if time.time() - os.path.getmtime(cache_file) < CACHE_TTL:
            with open(cache_file, encoding="utf-8") as f:
                return json.load(f)
    try:
        r = requests.get(
            SEARX_URL + "/search",
            params={"q": query, "format": "json", "language": "en",
                    "safesearch": "1", "pageno": 1},
            timeout=10,
        )
        r.raise_for_status()
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        print(f"SearXNG недоступен: {e}")
        return []
    out = []
    for res in data.get("results", []):
        content = (res.get("content") or "").strip()
        if len(content) < 50:
            continue
        out.append({"title": res.get("title"), "url": res.get("url"),
                    "content": content[:1200]})
        if len(out) >= num:
            break
    if out:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    return out


if __name__ == "__main__":
    for item in searx_search("STM32G474 ADC DMA circular"):
        print(item["title"], item["url"])
