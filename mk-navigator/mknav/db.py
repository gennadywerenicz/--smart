# -*- coding: utf-8 -*-
"""База знаний mk-navigator: SQLite FTS5 поверх учебника G474, методик
навигатора, знаний mk-coder и документации, добавленной пользователем.
Импорт как в mk-coder-db: PDF (pdftotext/pypdf), .txt, .md; дедупликация
по хэшу, --replace для новой ревизии. База не фантазирует: поиск
возвращает фрагменты с источником, пустой результат — честный need_manual."""
import os
import re
import hashlib
import sqlite3
import subprocess
import urllib.parse

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE, "data", "knowledge.db")
CHUNK_MAX = 1600

SCHEMA = """
CREATE TABLE IF NOT EXISTS sources(
  id INTEGER PRIMARY KEY, path TEXT UNIQUE, kind TEXT, title TEXT,
  vendor TEXT DEFAULT '', doc_id TEXT DEFAULT '', revision TEXT DEFAULT '',
  language TEXT DEFAULT '', sha256 TEXT, page_count INTEGER DEFAULT 0,
  imported_at TEXT DEFAULT (datetime('now')));
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY, source_id INTEGER REFERENCES sources(id),
  seq INTEGER, page INTEGER DEFAULT 0, heading TEXT DEFAULT '', text TEXT);
CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5(
  text, heading, content='chunks', content_rowid='id',
  tokenize='unicode61');
CREATE TRIGGER IF NOT EXISTS chunks_ai AFTER INSERT ON chunks BEGIN
  INSERT INTO chunks_fts(rowid, text, heading)
  VALUES (new.id, new.text, new.heading); END;
CREATE TRIGGER IF NOT EXISTS chunks_ad AFTER DELETE ON chunks BEGIN
  INSERT INTO chunks_fts(chunks_fts, rowid, text, heading)
  VALUES ('delete', old.id, old.text, old.heading); END;
"""


def connect(db_path=DB_PATH):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def chunk_text(text, max_chars=CHUNK_MAX):
    """Резать по абзацам/заголовкам на фрагменты до max_chars.
    Возвращает [(heading, chunk)]."""
    out, heading, buf = [], "", []
    size = 0

    def flush():
        nonlocal buf, size
        if buf:
            out.append((heading, "\n".join(buf).strip()))
            buf, size = [], 0

    for para in re.split(r"\n\s*\n", text):
        para = para.strip()
        if not para:
            continue
        if para.startswith("#"):
            flush()
            heading = para.lstrip("# ").splitlines()[0][:120]
        if size + len(para) > max_chars and buf:
            flush()
        # длинный абзац режем жёстко
        while len(para) > max_chars:
            flush()
            out.append((heading, para[:max_chars]))
            para = para[max_chars:]
        buf.append(para)
        size += len(para) + 2
    flush()
    return [(h, c) for h, c in out if c]


def _read_pdf(path):
    """Текст PDF постранично: pdftotext, иначе pypdf. [(page, text)]."""
    try:
        r = subprocess.run(["pdftotext", "-layout", path, "-"],
                           capture_output=True, timeout=300)
        if r.returncode == 0 and r.stdout:
            pages = r.stdout.decode("utf-8", "replace").split("\f")
            return [(i + 1, p) for i, p in enumerate(pages) if p.strip()]
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        from pypdf import PdfReader  # необязательная зависимость
        reader = PdfReader(path)
        return [(i + 1, p.extract_text() or "")
                for i, p in enumerate(reader.pages)]
    except Exception as e:
        raise ImportError(
            f"Не могу прочитать PDF {path}: нужен pdftotext "
            f"(sudo apt install poppler-utils) или pypdf. ({e})")


def read_document(path):
    """[(page, text)] для .pdf/.txt/.md/.c/.h"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        return _read_pdf(path)
    with open(path, encoding="utf-8", errors="replace") as f:
        return [(0, f.read())]


def import_file(conn, path, kind="manual", meta=None, replace=False,
                dry_run=False):
    """Импорт одного файла. Возвращает dict со статусом.
    Статусы: imported / replaced / skipped-duplicate / dry-run."""
    meta = meta or {}
    path = os.path.abspath(path)
    with open(path, "rb") as f:
        sha = hashlib.sha256(f.read()).hexdigest()
    row = conn.execute("SELECT id, sha256 FROM sources WHERE path=?",
                       (path,)).fetchone()
    if row and row["sha256"] == sha and not replace:
        n = conn.execute("SELECT COUNT(*) c FROM chunks WHERE source_id=?",
                         (row["id"],)).fetchone()["c"]
        return {"status": "skipped-duplicate", "path": path, "chunks": n,
                "pages": 0}
    pages = read_document(path)
    chunks = []
    for page, text in pages:
        for heading, chunk in chunk_text(text):
            chunks.append((page, heading, chunk))
    if dry_run:
        return {"status": "dry-run", "path": path, "chunks": len(chunks),
                "pages": len(pages)}
    if row:  # новая ревизия того же пути
        conn.execute("DELETE FROM chunks WHERE source_id=?", (row["id"],))
        conn.execute("DELETE FROM sources WHERE id=?", (row["id"],))
        status = "replaced"
    else:
        status = "imported"
    cur = conn.execute(
        "INSERT INTO sources(path,kind,title,vendor,doc_id,revision,"
        "language,sha256,page_count) VALUES (?,?,?,?,?,?,?,?,?)",
        (path, kind, meta.get("title") or os.path.basename(path),
         meta.get("vendor", ""), meta.get("doc_id", ""),
         meta.get("revision", ""), meta.get("language", ""), sha,
         len(pages)))
    sid = cur.lastrowid
    conn.executemany(
        "INSERT INTO chunks(source_id,seq,page,heading,text) "
        "VALUES (?,?,?,?,?)",
        [(sid, i, p, h, t) for i, (p, h, t) in enumerate(chunks)])
    conn.commit()
    return {"status": status, "path": path, "chunks": len(chunks),
            "pages": len(pages)}


def _mk_coder_marker(path):
    """Стабильный путь происхождения без абсолютных путей пользователя."""
    clean = path.replace("\\", "/")
    while clean.startswith("../"):
        clean = clean[3:]
    return "mk-coder-db://" + clean.lstrip("/")


def import_from_mk_coder(conn, source_db, dry_run=False):
    """Перенести документацию из базы mk-coder-db в mk-navigator.

    Переносятся все заводские мануалы (kind='manual') и локальные
    документы mk-coder, которых ещё нет в навигаторе. Учебник
    STM32G474 и папка knowledge/ не дублируются: они уже лежат в
    knowledge/textbook-g474/ и knowledge/mk-coder/ навигатора.
    Источник, производитель, документ, ревизия, язык, число страниц,
    заголовок раздела и страница фрагмента сохраняются. Дедупликация:
    по sha256, по пути происхождения и по паре документ+ревизия;
    изменившийся источник с тем же путём заменяется.

    ВНИМАНИЕ: после переноса data/knowledge.db содержит заводские
    мануалы и не должна попадать в публичный репозиторий.
    """
    source_db = os.path.abspath(os.path.expanduser(source_db))
    if not os.path.isfile(source_db):
        raise ImportError(f"Нет базы mk-coder-db: {source_db}")
    uri = "file:" + urllib.parse.quote(source_db) + "?mode=ro"
    src = sqlite3.connect(uri, uri=True)
    src.row_factory = sqlite3.Row
    try:
        tables = {r[0] for r in src.execute(
            "SELECT name FROM sqlite_master WHERE type='table'")}
        if not {"sources", "chunks"}.issubset(tables):
            raise ImportError(
                f"В {source_db} нет таблиц sources/chunks mk-coder-db.")
        excluded = src.execute(
            "SELECT COUNT(*) AS sources, "
            "(SELECT COUNT(*) FROM chunks c JOIN sources s "
            " ON s.id=c.source_id WHERE s.kind='local' AND "
            " (s.path LIKE '../stm32g474-textbook/%' "
            "  OR s.path LIKE 'knowledge/%')) AS chunks "
            "FROM sources WHERE kind='local' AND "
            "(path LIKE '../stm32g474-textbook/%' "
            " OR path LIKE 'knowledge/%')").fetchone()
        rows = src.execute(
            "SELECT * FROM sources WHERE kind='manual' OR "
            "(kind='local' AND path NOT LIKE '../stm32g474-textbook/%' "
            " AND path NOT LIKE 'knowledge/%') "
            "ORDER BY CASE kind WHEN 'manual' THEN 0 ELSE 1 END, "
            "vendor, doc_id, path").fetchall()
        result = {"added_sources": 0, "added_chunks": 0,
                  "replaced_sources": 0, "replaced_chunks": 0,
                  "skipped_sources": 0, "skipped_chunks": 0,
                  "excluded_sources": excluded["sources"],
                  "excluded_chunks": excluded["chunks"],
                  "by_kind": {}, "details": []}
        seen_paths, seen_sha, seen_doc = set(), set(), set()
        try:
            for s in rows:
                chunks = src.execute(
                    "SELECT heading, body, page_from, page_to FROM chunks "
                    "WHERE source_id=? ORDER BY id", (s["id"],)).fetchall()
                kind = "manual" if s["kind"] == "manual" else "knowledge"
                marker = _mk_coder_marker(s["path"])
                sha = s["sha256"] or ""
                if not sha:
                    h = hashlib.sha256()
                    h.update((s["title"] or "").encode("utf-8"))
                    for c in chunks:
                        h.update((c["heading"] or "").encode("utf-8"))
                        h.update((c["body"] or "").encode("utf-8"))
                        h.update(str(c["page_from"] or "").encode("ascii"))
                    sha = h.hexdigest()
                doc_key = (s["vendor"], s["doc_id"], s["revision"]) \
                    if kind == "manual" and s["doc_id"] else None
                existing = conn.execute(
                    "SELECT id, sha256 FROM sources WHERE path=?",
                    (marker,)).fetchone()
                duplicate = (
                    marker in seen_paths or sha in seen_sha
                    or (doc_key is not None and doc_key in seen_doc)
                    or conn.execute(
                        "SELECT 1 FROM sources WHERE sha256=?",
                        (sha,)).fetchone() is not None
                    or (doc_key is not None and conn.execute(
                        "SELECT 1 FROM sources WHERE kind='manual' "
                        "AND vendor=? AND doc_id=? AND revision=? "
                        "AND path<>?",
                        (*doc_key, marker)).fetchone() is not None))
                if existing and existing["sha256"] == sha:
                    duplicate = True
                if duplicate and not (existing
                                      and existing["sha256"] != sha
                                      and marker not in seen_paths
                                      and sha not in seen_sha):
                    status = "skipped-duplicate"
                    result["skipped_sources"] += 1
                    result["skipped_chunks"] += len(chunks)
                else:
                    status = "replaced" if existing else "imported"
                    if not dry_run:
                        if existing:
                            conn.execute(
                                "DELETE FROM chunks WHERE source_id=?",
                                (existing["id"],))
                            conn.execute(
                                "DELETE FROM sources WHERE id=?",
                                (existing["id"],))
                        cur = conn.execute(
                            "INSERT INTO sources(path,kind,title,vendor,"
                            "doc_id,revision,language,sha256,page_count,"
                            "imported_at) VALUES (?,?,?,?,?,?,?,?,?,"
                            "COALESCE(NULLIF(?,''),datetime('now')))",
                            (marker, kind, s["title"], s["vendor"],
                             s["doc_id"], s["revision"], s["language"],
                             sha, s["page_count"], s["imported_at"]))
                        sid = cur.lastrowid
                        prepared = []
                        for i, c in enumerate(chunks):
                            heading = c["heading"] or ""
                            if kind == "manual":
                                meta = " ".join(x for x in [
                                    s["doc_id"],
                                    ("rev " + s["revision"])
                                    if s["revision"] else ""] if x)
                                if meta and meta not in heading:
                                    heading = (heading + f" [{meta}]").strip()
                                if (c["page_from"] and c["page_to"]
                                        and c["page_to"] > c["page_from"]):
                                    heading += (f" стр. {c['page_from']}"
                                                f"–{c['page_to']}")
                            prepared.append(
                                (sid, i, c["page_from"] or 0, heading,
                                 c["body"]))
                        conn.executemany(
                            "INSERT INTO chunks(source_id,seq,page,"
                            "heading,text) VALUES (?,?,?,?,?)", prepared)
                    if status == "replaced":
                        result["replaced_sources"] += 1
                        result["replaced_chunks"] += len(chunks)
                    else:
                        result["added_sources"] += 1
                        result["added_chunks"] += len(chunks)
                    by = result["by_kind"].setdefault(
                        kind, {"sources": 0, "chunks": 0})
                    by["sources"] += 1
                    by["chunks"] += len(chunks)
                seen_paths.add(marker)
                seen_sha.add(sha)
                if doc_key is not None:
                    seen_doc.add(doc_key)
                result["details"].append({
                    "status": status, "kind": kind, "path": marker,
                    "title": s["title"], "vendor": s["vendor"],
                    "doc_id": s["doc_id"], "revision": s["revision"],
                    "pages": s["page_count"], "chunks": len(chunks)})
            if dry_run:
                conn.rollback()
            else:
                conn.commit()
        except Exception:
            conn.rollback()
            raise
        return result
    finally:
        src.close()


def iter_files(paths, exts=(".pdf", ".txt", ".md", ".c", ".h")):
    out = []
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if not d.startswith(".")]
                for name in sorted(files):
                    if name.lower().endswith(exts):
                        out.append(os.path.join(root, name))
        elif os.path.isfile(p):
            out.append(p)
        else:
            raise ImportError(f"Нет такого файла или папки: {p}")
    return out


def build_base(conn, base=BASE, log=print):
    """Пересобрать встроенную базу: учебник + методики + знания mk-coder.
    Пользовательские мануалы (kind='manual') не трогаются."""
    plan = [(os.path.join(base, "knowledge", "textbook-g474"), "textbook"),
            (os.path.join(base, "knowledge", "mk-coder"), "knowledge"),
            (os.path.join(base, "methods"), "method")]
    total_files = total_chunks = 0
    for folder, kind in plan:
        if not os.path.isdir(folder):
            log(f"Пропуск: нет папки {folder}")
            continue
        for path in iter_files([folder]):
            r = import_file(conn, path, kind=kind)
            total_files += 1
            total_chunks += r["chunks"]
    log(f"База: файлов {total_files}, фрагментов {total_chunks}.")
    return total_files, total_chunks


def list_sources(conn):
    return conn.execute(
        "SELECT s.*, COUNT(c.id) AS chunks FROM sources s "
        "LEFT JOIN chunks c ON c.source_id=s.id "
        "GROUP BY s.id ORDER BY s.kind, s.path").fetchall()


def stats(conn):
    row = conn.execute(
        "SELECT (SELECT COUNT(*) FROM sources) src, "
        "(SELECT COUNT(*) FROM chunks) chunks").fetchone()
    by_kind = conn.execute(
        "SELECT kind, COUNT(*) n FROM sources GROUP BY kind").fetchall()
    return {"sources": row["src"], "chunks": row["chunks"],
            "by_kind": {r["kind"]: r["n"] for r in by_kind}}


def search(conn, query, limit=10):
    """FTS5-поиск. Слова через AND, при пустом — через OR.
    Возвращает [dict(source, kind, page, heading, snippet)]."""
    words = [w for w in re.split(r"[^\w\-]+", query, flags=re.U)
             if len(w) > 2]
    if not words:
        return []
    for joiner in (" AND ", " OR "):
        fts_q = joiner.join(f'"{w}"' for w in words)
        try:
            rows = conn.execute(
                "SELECT s.path, s.kind, s.title, c.page, c.heading, "
                "snippet(chunks_fts, 0, '[', ']', ' ... ', 24) AS snip, "
                "bm25(chunks_fts) AS rank "
                "FROM chunks_fts JOIN chunks c ON c.id=chunks_fts.rowid "
                "JOIN sources s ON s.id=c.source_id "
                "WHERE chunks_fts MATCH ? ORDER BY rank LIMIT ?",
                (fts_q, limit)).fetchall()
        except sqlite3.OperationalError:
            rows = []
        if rows:
            return [dict(r) for r in rows]
    return []
