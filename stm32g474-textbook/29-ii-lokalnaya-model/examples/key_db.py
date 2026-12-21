"""База знаний по ключам: SQLite FTS5, без векторов (модуль 29, файл 03).

Одна таблица FTS5 — нет рассинхрона между обычной таблицей и индексом.
Дубли отсекаем проверкой title+content перед вставкой. Поле keys —
термины и синонимы, по которым кусок будут искать; source UNINDEXED —
только ссылка на источник для ответа модели.

Проверка на временной базе:  python3 key_db.py --selftest
Демо:                        python3 key_db.py
"""
import os
import re
import sqlite3
import sys
import tempfile

SYNONYMS = {
    "дедтайм": "deadtime",
    "брейк": "break",
    "шим": "pwm",
    "перегрев": "overheat",
}
STOP = {"как", "что", "для", "при", "или", "это", "не", "на", "в", "и", "а"}


def normalize(text: str) -> str:
    text = text.lower().replace("ё", "е")
    words = re.findall(r"[a-z0-9а-я]+", text)
    # Синонимы по целым словам, не подстрокой: иначе ложные замены.
    return " ".join(SYNONYMS.get(w, w) for w in words)


def connect(path: str = "knowledge.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge USING fts5("
        "title, content, keys, source UNINDEXED, tokenize='unicode61')"
    )
    return conn


def add_knowledge(conn, keys, title, content, source="manual") -> bool:
    """True если добавили, False если такая запись уже есть (дубль).
    В базу пишет человек после проверки; ответы модели сюда не льют."""
    exists = conn.execute(
        "SELECT 1 FROM knowledge WHERE title = ? AND content = ? LIMIT 1",
        (title, content),
    ).fetchone()
    if exists:
        return False
    conn.execute(
        "INSERT INTO knowledge (title, content, keys, source) VALUES (?, ?, ?, ?)",
        (title, content, normalize(" ".join(keys)), source),
    )
    conn.commit()
    return True


def search_by_keys(conn, query: str, limit: int = 3):
    """Поиск по словам вопроса. Каждое слово в кавычках, соединяем OR:
    обычный вопрос со знаками препинания не ломает синтаксис FTS5.
    rank в FTS5 (BM25): меньше = лучше, поэтому ORDER BY rank.
    unicode61 без русского стемминга: «мосфет» и «мосфета» — разные
    токены, помогают ключи и синонимы."""
    words = [w for w in normalize(query).split() if w not in STOP and len(w) > 1]
    if not words:
        return []
    match = " OR ".join(f'"{w}"' for w in words)
    rows = conn.execute(
        "SELECT title, content, source FROM knowledge "
        "WHERE knowledge MATCH ? ORDER BY rank LIMIT ?",
        (match, limit),
    ).fetchall()
    return [{"title": r[0], "content": r[1], "source": r[2]} for r in rows]


def fill_demo(db) -> None:
    add_knowledge(db, ["G474", "ADC", "DMA"], "ADC DMA",
                  "ADC G474: DMA Circular, HAL_ADC_Start_DMA, иначе один замер и стоп.")
    add_knowledge(db, ["G474", "TIM", "deadtime", "дедтайм"], "Dead Time",
                  "TIM1 BDTR DTG: dead time считать по даташиту драйвера и ключей, "
                  "проверять осциллографом паузу между верхним и нижним ключом.")
    add_knowledge(db, ["G474", "fault", "break", "брейк"], "Break",
                  "Break от компаратора напрямую в TIM1, без процессора.")


def selftest() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        db = connect(os.path.join(tmp, "test.db"))
        fill_demo(db)
        # Дубль отсекается.
        assert add_knowledge(db, ["ADC"], "ADC DMA",
                             "ADC G474: DMA Circular, HAL_ADC_Start_DMA, "
                             "иначе один замер и стоп.") is False
        # Вопрос с пунктуацией и русским синонимом не ломает MATCH.
        hits = search_by_keys(db, "дедтайм для мосфета?!")
        assert hits and hits[0]["title"] == "Dead Time", hits
        hits = search_by_keys(db, "ADC один замер и стоп")
        assert hits and hits[0]["title"] == "ADC DMA", hits
        assert search_by_keys(db, "как что для") == []  # только стоп-слова
    print("key_db selftest OK: вставка, дубль, поиск с пунктуацией и синонимом")


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        db = connect(os.environ.get("KNOWLEDGE_DB", "knowledge.db"))
        fill_demo(db)
        for hit in search_by_keys(db, "дедтайм для мосфета?!"):
            print(hit)
