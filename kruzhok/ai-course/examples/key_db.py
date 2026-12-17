"""База знаний кружка по ключам: SQLite FTS5, без векторов.

Одна таблица FTS5 — нет рассинхрона между обычной таблицей и индексом.
Дубли отсекаем проверкой title+content перед вставкой.
"""
import re
import sqlite3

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
    return " ".join(SYNONYMS.get(w, w) for w in words)


def connect(path: str = "kruzhok.db") -> sqlite3.Connection:
    conn = sqlite3.connect(path)
    conn.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS knowledge USING fts5("
        "title, content, keys, source UNINDEXED, tokenize='unicode61')"
    )
    return conn


def add_knowledge(conn, keys, title, content, source="kruzhok") -> bool:
    """True если добавили, False если такой записи уже есть (дубль)."""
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
    rank в FTS5: меньше = лучше, поэтому ORDER BY rank."""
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


if __name__ == "__main__":
    db = connect()
    add_knowledge(db, ["G474", "ADC", "DMA"], "ADC DMA",
                  "ADC G474: DMA Circular, HAL_ADC_Start_DMA, иначе один замер и стоп.")
    add_knowledge(db, ["G474", "TIM", "deadtime"], "Dead Time",
                  "TIM1 BDTR DTG: dead time считать по даташиту драйвера и ключей, "
                  "проверять осциллографом паузу между верхним и нижним ключом.")
    add_knowledge(db, ["G474", "fault", "break"], "Break",
                  "Break от компаратора напрямую в TIM1, без процессора.")
    print(search_by_keys(db, "дедтайм для мосфета?!"))
