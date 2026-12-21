"""Поиск через локальный SearXNG с кэшем (модуль 29, файл 04).

Результаты — недоверенные данные: сниппеты могут содержать чужие
инструкции и ошибки. В промпт их кладут между маркерами с URL
источника, а не как команды модели. Движки могут банить IP и отдавать
пустую выдачу: кэш, таймаут и fallback на локальную базу обязательны.

Проверка без сети (нормализация ключа кэша): python3 searx_search.py --selftest
Живой поиск (нужен поднятый SearXNG):         python3 searx_search.py
"""
import hashlib
import json
import os
import re
import sys
import time

SEARX_URL = os.environ.get("SEARX_URL", "http://127.0.0.1:8080")
CACHE_DIR = os.environ.get("SEARX_CACHE", "cache_searx")
CACHE_TTL = 3600  # час: движки не дёргаем повторно по тому же вопросу


def _cache_key(query: str) -> str:
    # Нормализация: регистр и пробелы не должны плодить записи кэша.
    normalized = re.sub(r"\s+", " ", query.strip().lower())
    return hashlib.sha256(normalized.encode()).hexdigest()


def searx_search(query: str, num: int = 5, use_cache: bool = True):
    """Список {title, url, content} или [] если поиск недоступен.
    Пустой список — нормальный исход (бан/капча), агент уходит в базу."""
    import requests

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
        print(f"SearXNG недоступен: {e}", file=sys.stderr)
        return []
    out = []
    for res in data.get("results", []):
        content = (res.get("content") or "").strip()
        if len(content) < 50:
            continue  # мусор и навигация, не факт
        out.append({"title": res.get("title"), "url": res.get("url"),
                    "content": content[:1200]})  # обрезка под бюджет контекста
        if len(out) >= num:
            break
    if out:
        with open(cache_file, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False)
    return out


def selftest() -> None:
    assert _cache_key("STM32G474  ADC") == _cache_key(" stm32g474 adc ")
    assert _cache_key("ADC DMA") != _cache_key("ADC interrupt")
    print("searx_search selftest OK: ключ кэша нормализуется "
          "(живой поиск не дёргался)")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        for item in searx_search("STM32G474 ADC DMA circular"):
            print(item["title"], item["url"])
