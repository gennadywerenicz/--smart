# 02. SQLite из кода: копипаст

Рабочий комплект целиком — [examples/db_sqlite.py](examples/db_sqlite.py),
`python3 db_sqlite.py --selftest` проверяет 11 случаев без своих
данных. Ниже — те же приёмы по одному, с объяснением зачем.

## Подключение: четыре PRAGMA

```python
import sqlite3

con = sqlite3.connect("app.db")       # файл создастся сам
con.row_factory = sqlite3.Row         # row["temp_c"], а не row[2]
con.execute("PRAGMA journal_mode=WAL")    # читатели не ждут писателя
con.execute("PRAGMA foreign_keys=ON")     # иначе FK не проверяются!
con.execute("PRAGMA busy_timeout=5000")   # замок занят — ждать 5 с
con.execute("PRAGMA synchronous=NORMAL")  # в WAL этого достаточно
```

Главная ловушка: `foreign_keys` и `busy_timeout` — настройки
соединения. Открыл новое соединение без них — внешние ключи
снова декорация, а конкурентная запись падает с
`database is locked` вместо ожидания. Поэтому подключение —
всегда одной функцией `connect()`, как в примере, а не
`sqlite3.connect` по местам.

## Схема и инициализация

```python
with con:  # транзакция
    con.executescript("""
        CREATE TABLE IF NOT EXISTS devices (
            id   INTEGER PRIMARY KEY,
            name TEXT NOT NULL UNIQUE
        );
        CREATE TABLE IF NOT EXISTS readings (
            id        INTEGER PRIMARY KEY,
            device_id INTEGER NOT NULL REFERENCES devices(id),
            ts        TEXT NOT NULL,
            temp_c    REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_readings_device_ts
            ON readings(device_id, ts);
    """)
```

`IF NOT EXISTS` делает инициализацию идемпотентной: программу
можно запускать сколько угодно раз. Изменение существующей
схемы — миграции, файл 05.

Время в SQLite хранят строкой ISO-8601 UTC
(`2026-12-21T12:00:00Z`): сортировка строк = сортировка времени,
сравнения `ts >= ?` работают, часовой пояс не теряется.

## CRUD параметрами

```python
# Вставка, id новой строки — lastrowid
with con:
    cur = con.execute("INSERT INTO devices(name) VALUES (?)", (name,))
device_id = cur.lastrowid

# Выборка одной строки
row = con.execute("SELECT id FROM devices WHERE name = ?",
                  (name,)).fetchone()   # None, если нет

# Обновление и удаление: rowcount — сколько строк тронуто
with con:
    cur = con.execute("UPDATE devices SET name = ? WHERE id = ?",
                      (new_name, device_id))
    if cur.rowcount == 0:
        raise KeyError(device_id)       # такого устройства нет

# Именованные параметры — читаемее при многих полях
con.execute(
    "INSERT INTO readings(device_id, ts, temp_c)"
    " VALUES (:dev, :ts, :temp)",
    {"dev": device_id, "ts": ts, "temp": temp_c})
```

## Пакетная вставка: executemany

```python
rows = [(dev, ts, temp, note), ...]     # список кортежей
with con:                                # одна транзакция на весь пакет
    con.executemany(
        "INSERT INTO readings(device_id, ts, temp_c, note)"
        " VALUES (?, ?, ?, ?)", rows)
```

Цифры: вставка по одной строке с commit каждой — это fsync на
каждую строку, сотни строк в секунду. Пакет одной транзакцией —
десятки тысяч в секунду. Разница не в SQL, а в числе коммитов.

## Транзакция и откат

```python
try:
    with con:
        con.execute("INSERT INTO readings(...) VALUES (...)", ...)
        con.execute("INSERT INTO readings(...) VALUES (...)", bad)  # FK!
except sqlite3.IntegrityError:
    pass  # обе вставки откатились, частичной записи нет
```

`with con:` коммитит при нормальном выходе и откатывает при
исключении. Соединение при этом остаётся открытым.

## UPSERT: вставить или обновить

```python
con.execute("""
    INSERT INTO devices(name) VALUES (?)
    ON CONFLICT(name) DO NOTHING
""", (name,))
row = con.execute("SELECT id FROM devices WHERE name = ?",
                  (name,)).fetchone()
```

Или `DO UPDATE SET ...` с `excluded.столбец` — значение из
попытки вставки. Работает при UNIQUE-ограничении на `name`.

## Поиск по тексту: LIKE и FTS5

```python
# Подстрока: % и _ в тексте пользователя экранируем (см. search_note
# в примере), иначе они сработают как wildcards.
con.execute("SELECT ... WHERE note LIKE ? ESCAPE '\\'",
            (f"%{escaped}%",))
```

LIKE по подстроке индекс не использует — полный скан таблицы.
Для поиска по словам в большом тексте — FTS5, как в модуле 29
(RAG на SQLite FTS5): виртуальная таблица, `MATCH`, ранжирование.
Честно: русской морфологии у FTS5 нет, «датчик» и «датчика» —
разные слова.

## Бэкап живой базы

```python
dest = sqlite3.connect("backup.db")
con.backup(dest)   # штатный API: согласованный снимок работающей базы
dest.close()
```

Копировать файл `app.db` руками в WAL-режиме нельзя: свежие
данные могут лежать в `app.db-wal`, копия без него — вчерашняя
база. Проверка бэкапа: `PRAGMA integrity_check` должен дать `ok`,
и бэкап, который не открывали, — не бэкап.

## Потоки

Соединение SQLite по умолчанию нельзя делить между потоками
(`check_same_thread=True`). Правильные варианты:

1. Соединение на поток (открывать в том потоке, где работаешь).
2. Один писатель-очередь: все записи через один поток, читатели
   своими соединениями — WAL это позволяет.
3. `check_same_thread=False` плюс свой замок вокруг каждого
   обращения. Работает, но легко забыть замок в одном месте.

Для журнала телеметрии вариант 2 — самый спокойный.

## Когда SQLite уже мало

- Писателей много и одновременно, записи конфликтуют каждый день.
- База нужна нескольким машинам по сети. SQLite по NFS/SMB —
  прямой путь к порче файла, замки там не работают честно.
- Нужны права пользователей, репликация, сложные типы.

Тогда PostgreSQL, следующий файл. Схема и SQL при этом почти
те же — меняется драйвер, плейсхолдеры и пара типов.
