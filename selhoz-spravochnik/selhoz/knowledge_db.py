"""База знаний SQLite FTS5 из тех же файлов справочника.

Второй вариант справочника: не меню для человека, а база для локальной
модели. Данные не дублируются вручную: build_db.py собирает базу из
data/**/*.md через тот же каталог, что и программа-меню, поэтому
программа и база не расходятся. Фрагмент = кусок раздела вида с
указанием вида и раздела, чтобы модель ссылалась на источник.
"""
import os
import re
import sqlite3

from .core import DATA, ROOT, _normalize, all_species, load_catalog, stem_word

DB_PATH = os.path.join(ROOT, "data", "selhoz.db")
CHUNK_MAX_CHARS = 1800


def _chunks(body, max_chars=CHUNK_MAX_CHARS):
    """Режет текст раздела на фрагменты по строкам, не рвёт буллеты."""
    chunks = []
    current = []
    size = 0
    for line in body.splitlines():
        line = line.strip()
        if not line:
            continue
        if current and size + len(line) > max_chars:
            chunks.append("\n".join(current))
            current = []
            size = 0
        current.append(line)
        size += len(line) + 1
    if current:
        chunks.append("\n".join(current))
    return chunks


def build_database(db_path=None, data_dir=None):
    """Собирает базу из файлов справочника. Возвращает (видов, фрагментов)."""
    db_path = db_path or DB_PATH
    catalog = load_catalog(data_dir or DATA)
    species = all_species(catalog)
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)
    con = sqlite3.connect(db_path)
    try:
        con.execute(
            "CREATE TABLE fragments ("
            "id INTEGER PRIMARY KEY, grp TEXT, category TEXT, slug TEXT, "
            "title TEXT, section TEXT, keywords TEXT, text TEXT)"
        )
        con.execute(
            "CREATE VIRTUAL TABLE fragments_fts USING fts5("
            "text, title, section, keywords, slug UNINDEXED)"
        )
        count = 0
        for sp in species:
            for section, body in sp.sections:
                for chunk in _chunks(body):
                    count += 1
                    con.execute(
                        "INSERT INTO fragments VALUES (?,?,?,?,?,?,?,?)",
                        (count, sp.group, sp.category, sp.slug, sp.title,
                         section, sp.keywords, chunk),
                    )
                    # В FTS кладём нормализованный текст (ё -> е,
                    # нижний регистр), иначе запрос "пчелы" не найдёт
                    # "пчёлы". Оригинал остаётся в таблице fragments.
                    con.execute(
                        "INSERT INTO fragments_fts(rowid, text, title, "
                        "section, keywords, slug) VALUES (?,?,?,?,?,?)",
                        (count, _normalize(chunk), _normalize(sp.title),
                         _normalize(section), _normalize(sp.keywords),
                         sp.slug),
                    )
        con.commit()
    finally:
        con.close()
    return len(species), count


def _fts_query(query):
    words = [stem_word(w) for w in
             re.split(r"[^0-9a-zа-я]+", _normalize(query)) if len(w) > 2]
    if not words:
        return None
    # Префиксный поиск по основе: "клубник*" находит клубника/клубники,
    # "лошад*" — лошадь/лошади/лошадью. Двойники латиницы чинит _normalize.
    return " OR ".join(f'"{w}"*' for w in words)


def search_db(query, db_path=None, limit=8):
    """Ищет фрагменты в базе. Возвращает список dict с источником."""
    db_path = db_path or DB_PATH
    fts = _fts_query(query)
    if fts is None or not os.path.exists(db_path):
        return []
    con = sqlite3.connect(db_path)
    con.row_factory = sqlite3.Row
    try:
        # Веса bm25: ключевые слова и название важнее текста, иначе
        # "тимпания" уводит в клевер вместо коров. Берём с запасом и
        # режем до двух фрагментов одного вида: модели нужна широта
        # источников, а не пять кусков одного файла.
        rows = con.execute(
            "SELECT f.id, f.grp, f.category, f.slug, f.title, f.section, "
            "f.text, bm25(fragments_fts, 1.0, 5.0, 3.0, 8.0, 0.0) AS rank "
            "FROM fragments_fts JOIN fragments f ON f.id = fragments_fts.rowid "
            "WHERE fragments_fts MATCH ? ORDER BY rank LIMIT ?",
            (fts, limit * 6),
        ).fetchall()
    finally:
        con.close()
    result = []
    per_slug = {}
    for row in rows:
        slug = row["slug"]
        if per_slug.get(slug, 0) >= 2:
            continue
        per_slug[slug] = per_slug.get(slug, 0) + 1
        result.append(dict(row))
        if len(result) >= limit:
            break
    return result


def db_stats(db_path=None):
    db_path = db_path or DB_PATH
    if not os.path.exists(db_path):
        return None
    con = sqlite3.connect(db_path)
    try:
        fragments = con.execute("SELECT COUNT(*) FROM fragments").fetchone()[0]
        species = con.execute(
            "SELECT COUNT(DISTINCT slug) FROM fragments").fetchone()[0]
    finally:
        con.close()
    return species, fragments
