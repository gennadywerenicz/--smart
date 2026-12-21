#!/usr/bin/env python3
"""SQLite API копипастом: журнал телеметрии устройств.

Стандартная библиотека, ставить нечего: sqlite3 уже в Python.
Запуск:
    python3 db_sqlite.py --selftest   # проверка без своих данных
    python3 db_sqlite.py demo.db      # создать базу и показать выборку

Главные правила, ради которых файл написан:
  1. Значения в SQL — только параметрами (?), никогда f-строкой.
  2. foreign_keys и busy_timeout включаются на КАЖДОМ соединении:
     это настройки соединения, а не файла базы.
  3. Транзакция — блок `with con:`: commit при успехе,
     rollback при исключении. Соединение при этом НЕ закрывается.
"""

import sqlite3          # стандартный драйвер SQLite (DB-API 2.0)
import sys              # argv: аргументы командной строки
import tempfile         # временная папка для selftest
from pathlib import Path  # пути файлами, а не строками


SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS readings (
    id        INTEGER PRIMARY KEY,
    device_id INTEGER NOT NULL REFERENCES devices(id),
    ts        TEXT NOT NULL,          -- ISO-8601 UTC: '2026-12-21T12:00:00Z'
    temp_c    REAL NOT NULL,
    note      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_readings_device_ts
    ON readings(device_id, ts);
"""


def connect(path: str | Path) -> sqlite3.Connection:
    """Открыть соединение с правильными настройками.

    path — файл базы или ':memory:' (база только в памяти, для тестов).
    """
    con = sqlite3.connect(path)       # стандартная функция драйвера
    con.row_factory = sqlite3.Row     # строки как dict: row['temp_c']
    # PRAGMA — настройки SQLite; часть живёт только в соединении:
    con.execute("PRAGMA journal_mode=WAL")    # читатели не ждут писателя
    con.execute("PRAGMA foreign_keys=ON")     # иначе FK — декорация
    con.execute("PRAGMA busy_timeout=5000")   # ждать замок до 5 с, не падать
    con.execute("PRAGMA synchronous=NORMAL")  # баланс скорость/надёжность в WAL
    return con


def init_schema(con: sqlite3.Connection) -> None:
    """Создать таблицы, если их ещё нет. Повторный вызов безопасен."""
    with con:  # транзакция: всё или ничего
        con.executescript(SCHEMA)


def add_device(con: sqlite3.Connection, name: str) -> int:
    """Добавить устройство, вернуть его id. Дубликат имени — ошибка."""
    with con:
        cur = con.execute(
            "INSERT INTO devices(name) VALUES (?)",  # ? — параметр, не текст
            (name,),                                 # кортеж значений
        )
    return cur.lastrowid  # id вставленной строки


def add_reading(con: sqlite3.Connection, device_id: int, ts: str,
                temp_c: float, note: str = "") -> int:
    """Одно измерение. Чужие device_id отсечёт внешний ключ."""
    with con:
        cur = con.execute(
            "INSERT INTO readings(device_id, ts, temp_c, note)"
            " VALUES (?, ?, ?, ?)",
            (device_id, ts, temp_c, note),
        )
    return cur.lastrowid


def add_readings_batch(con: sqlite3.Connection,
                       rows: list[tuple[int, str, float, str]]) -> int:
    """Пакет измерений одной транзакцией: быстро и атомарно.

    rows — список кортежей (device_id, ts, temp_c, note).
    executemany (стандартный метод курсора) гонит один SQL по списку;
    10 000 строк так вставляются за доли секунды, по одной с commit —
    за десятки секунд, потому что каждый commit — запись на диск.
    """
    with con:
        con.executemany(
            "INSERT INTO readings(device_id, ts, temp_c, note)"
            " VALUES (?, ?, ?, ?)",
            rows,
        )
    return len(rows)


def latest(con: sqlite3.Connection, device_id: int,
           limit: int = 10) -> list[sqlite3.Row]:
    """Последние измерения устройства, свежие сверху."""
    return con.execute(
        "SELECT ts, temp_c, note FROM readings"
        " WHERE device_id = ? ORDER BY ts DESC LIMIT ?",
        (device_id, limit),
    ).fetchall()  # fetchall: все строки списком; для миллионов — итерация


def avg_temp(con: sqlite3.Connection, device_id: int,
             since_ts: str) -> float | None:
    """Средняя температура с момента since_ts; None, если данных нет."""
    row = con.execute(
        "SELECT AVG(temp_c) AS avg_c, COUNT(*) AS n FROM readings"
        " WHERE device_id = ? AND ts >= ?",
        (device_id, since_ts),
    ).fetchone()  # fetchone: одна строка или None
    return row["avg_c"] if row["n"] else None


def search_note(con: sqlite3.Connection, text: str) -> list[sqlite3.Row]:
    """Поиск по заметке. % и _ в тексте пользователя экранируем,
    иначе они сработают как wildcards LIKE, а не как буквы."""
    escaped = (text.replace("\\", "\\\\")
                   .replace("%", "\\%")
                   .replace("_", "\\_"))
    return con.execute(
        "SELECT ts, temp_c, note FROM readings"
        " WHERE note LIKE ? ESCAPE '\\' ORDER BY ts",
        (f"%{escaped}%",),  # % вокруг — уже наш шаблон, текст внутри безопасен
    ).fetchall()


def backup_to(con: sqlite3.Connection, dest_path: str | Path) -> None:
    """Живой бэкап работающей базы штатным API, а не копией файла:
    копия файла в WAL-режиме может потерять хвост из -wal."""
    dest = sqlite3.connect(dest_path)
    try:
        con.backup(dest)  # стандартный метод Connection.backup
    finally:
        dest.close()


def selftest() -> int:
    """Проверка на временной базе: CRUD, пакет, откат, FK, поиск, бэкап."""
    checks = 0

    def ok(cond: bool, label: str) -> None:
        nonlocal checks
        assert cond, label
        checks += 1

    with tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp) / "test.db"
        con = connect(db)
        init_schema(con)
        init_schema(con)  # повторная инициализация не падает

        dev = add_device(con, "kirpich-1")
        ok(dev == 1, "первое устройство id=1")

        # Инъекция как значение: должна лечь обычной строкой, не SQL.
        evil = "x'); DROP TABLE readings; --"
        add_reading(con, dev, "2026-12-21T10:00:00Z", 21.5, evil)
        rows = latest(con, dev)
        ok(rows[0]["note"] == evil, "инъекция сохранена как текст")
        ok(con.execute("SELECT COUNT(*) c FROM readings").fetchone()["c"] == 1,
           "таблица readings цела после 'инъекции'")

        n = add_readings_batch(con, [
            (dev, "2026-12-21T10:01:00Z", 22.0, "норма"),
            (dev, "2026-12-21T10:02:00Z", 23.0, "скидка 50%_точно"),
            (dev, "2026-12-21T10:03:00Z", 24.0, ""),
        ])
        ok(n == 3, "пакет из трёх строк")
        ok(avg_temp(con, dev, "2026-12-21T10:01:00Z") == 23.0,
           "средняя 22+23+24 = 23")
        ok(avg_temp(con, dev, "2030-01-01T00:00:00Z") is None,
           "нет данных — None, не 0")

        # LIKE-экранирование: ищем буквальные 50%_ , а не шаблон.
        found = search_note(con, "50%_")
        ok(len(found) == 1 and "50%_" in found[0]["note"],
           "поиск с % и _ как буквами")

        # Внешний ключ реально работает (foreign_keys=ON).
        try:
            add_reading(con, 999, "2026-12-21T10:04:00Z", 0.0)
            ok(False, "чужие device_id должны падать")
        except sqlite3.IntegrityError:
            ok(True, "FK отсёк device_id=999")

        # Откат транзакции: вторая вставка падает — первая тоже не ляжет.
        before = con.execute(
            "SELECT COUNT(*) c FROM readings").fetchone()["c"]
        try:
            with con:
                con.execute(
                    "INSERT INTO readings(device_id, ts, temp_c)"
                    " VALUES (?, ?, ?)",
                    (dev, "2026-12-21T10:05:00Z", 25.0))
                con.execute(
                    "INSERT INTO readings(device_id, ts, temp_c)"
                    " VALUES (?, ?, ?)",
                    (999, "2026-12-21T10:05:00Z", 25.0))  # FK-ошибка
        except sqlite3.IntegrityError:
            pass
        after = con.execute(
            "SELECT COUNT(*) c FROM readings").fetchone()["c"]
        ok(after == before, "откат: частичной записи не осталось")

        # Бэкап открывается и содержит те же данные.
        backup = Path(tmp) / "backup.db"
        backup_to(con, backup)
        con2 = connect(backup)
        cnt = con2.execute(
            "SELECT COUNT(*) c FROM readings").fetchone()["c"]
        ok(cnt == after, "бэкап содержит все строки")
        ok(con2.execute("PRAGMA integrity_check").fetchone()[0] == "ok",
           "integrity_check бэкапа ok")
        con2.close()
        con.close()

    print(f"db_sqlite selftest: {checks}/{checks} OK")
    return 0


def demo(path: str) -> int:
    con = connect(path)
    init_schema(con)
    try:
        dev = add_device(con, "kirpich-1")
    except sqlite3.IntegrityError:
        dev = con.execute(
            "SELECT id FROM devices WHERE name = ?",
            ("kirpich-1",)).fetchone()["id"]
    add_reading(con, dev, "2026-12-21T12:00:00Z", 21.5, "демо")
    for row in latest(con, dev, 5):
        print(row["ts"], row["temp_c"], row["note"])
    con.close()
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        raise SystemExit(selftest())
    raise SystemExit(demo(sys.argv[1] if len(sys.argv) > 1 else "demo.db"))
