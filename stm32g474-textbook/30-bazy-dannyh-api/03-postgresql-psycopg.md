# 03. PostgreSQL из кода: psycopg 3 и пул

Рабочий комплект — [examples/db_postgres.py](examples/db_postgres.py).
`--selftest` работает без сервера; демо требует `DATABASE_URL`
и живой PostgreSQL. Теория сервера — раздел 9 скелета
[00-skelet-baz-dannyh.txt](00-skelet-baz-dannyh.txt): Debian-файлы,
роли, pg_hba, VACUUM, бэкап.

## Установка и подключение

```bash
sudo apt install python3-psycopg python3-psycopg-pool
# или в venv: pip install "psycopg[binary,pool]"
export DATABASE_URL='postgresql://user:pass@localhost:5432/mydb'
```

Пароль — в окружении или в `~/.pgpass` (права 600), не в коде и
не в гите. В лог DSN печатают без пароля — в примере есть
`redact_dsn()`.

```python
import os
import psycopg
from psycopg.rows import dict_row

with psycopg.connect(os.environ["DATABASE_URL"],
                     row_factory=dict_row,
                     connect_timeout=5) as con:
    row = con.execute("SELECT 1 AS one").fetchone()
# выход из with: commit при успехе, rollback при исключении,
# соединение закрыто
```

Одиночное соединение годится скрипту. Приложению, которое живёт
и обслуживает запросы, нужен пул: соединение PostgreSQL — это
процесс на сервере, открывать его на каждый запрос дорого
(десятки миллисекунд и нагрузка на сервер).

## Пул

```python
from psycopg_pool import ConnectionPool
from psycopg.rows import dict_row

pool = ConnectionPool(
    os.environ["DATABASE_URL"],
    min_size=1, max_size=10,     # см. расчёт в файле 04
    timeout=10,                  # ждать свободное соединение, не вечно
    kwargs={"row_factory": dict_row, "connect_timeout": 5},
)

with pool.connection() as con:   # взяли; на выходе commit/rollback
    rows = con.execute(          # и возврат в пул, даже при исключении
        "SELECT ts, temp_c FROM readings WHERE device_id = %s",
        (device_id,)).fetchall()
```

Пул создаётся один на процесс при старте и закрывается при
остановке (`pool.close()`). Пул на каждый запрос — та же болезнь,
что соединение на каждый запрос, только с лишним кодом.

## Отличия SQL от SQLite

```python
# Плейсхолдер %s; буквальный процент в SQL пишется %%
con.execute("SELECT * FROM readings WHERE note LIKE %s", (f"%{text}%",))

# id новой строки: RETURNING, lastrowid в PostgreSQL нет
row = con.execute(
    "INSERT INTO devices(name) VALUES (%s) RETURNING id",
    (name,)).fetchone()
device_id = row["id"]

# UPSERT
row = con.execute("""
    INSERT INTO devices(name) VALUES (%s)
    ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name
    RETURNING id
""", (name,)).fetchone()

# Время: TIMESTAMPTZ, драйвер отдаёт datetime с часовым поясом
con.execute("INSERT INTO readings(device_id, ts, temp_c)"
            " VALUES (%s, now(), %s)", (device_id, 21.5))
```

Схема с типами PostgreSQL — в `SCHEMA` примера:
`BIGINT GENERATED ALWAYS AS IDENTITY` вместо `INTEGER PRIMARY KEY`,
`TIMESTAMPTZ` вместо текстового времени.

## Пакеты: executemany и COPY

```python
# Тысячи строк: executemany одной транзакцией
with pool.connection() as con:
    with con.cursor() as cur:
        cur.executemany(
            "INSERT INTO readings(device_id, ts, temp_c, note)"
            " VALUES (%s, %s, %s, %s)", rows)

# Десятки тысяч и выше: COPY, штатная быстрая загрузка
with pool.connection() as con:
    with con.cursor() as cur:
        with cur.copy("COPY readings(device_id, ts, temp_c, note)"
                      " FROM STDIN") as copy:
            for row in rows:
                copy.write_row(row)
```

COPY на порядок быстрее построчных INSERT: один поток данных
вместо разбора каждого запроса. Импорт лога, телеметрии, CSV —
через COPY.

## JSONB, массивы, свои типы

```python
# dict кладётся в JSONB сам, достаётся dict-ом
con.execute("INSERT INTO events(kind, payload) VALUES (%s, %s)",
            ("alarm", psycopg.types.json.Jsonb({"temp": 91.2})))
con.execute("SELECT payload->>'temp' AS t FROM events"
            " WHERE payload @> %s",
            (psycopg.types.json.Jsonb({"temp": 91.2}),))

# Список Python <-> массив PostgreSQL
con.execute("SELECT * FROM devices WHERE id = ANY(%s)", ([1, 2, 3],))
```

JSONB — для полей разной формы внутри реляционной схемы.
Ключи, по которым фильтруют каждый день, выносят в столбцы с
индексом; JSONB не замена схеме.

## Ошибка отравляет транзакцию

```python
with pool.connection() as con:
    try:
        con.execute("INSERT INTO devices(name) VALUES (%s)", (dup,))
    except psycopg.errors.UniqueViolation:
        pass
    # Дальше в этой транзакции запросы НЕ пойдут:
    # PostgreSQL отвечает "current transaction is aborted".
    # Нужен rollback (выход из with с исключением) или SAVEPOINT.
```

Если ошибка ожидаема и работу надо продолжить — savepoint:

```python
with pool.connection() as con:
    with con.transaction():            # SAVEPOINT внутри транзакции
        try:
            con.execute("INSERT ...", ...)
        except psycopg.errors.UniqueViolation:
            pass                        # откатился только savepoint
    con.execute("SELECT ...")           # транзакция жива
```

`con.transaction()` в psycopg — вложенная транзакция через
SAVEPOINT. Ошибка SQLSTATE доступна как `exc.sqlstate`:
`23505` unique, `23503` foreign key, `40P01` deadlock,
`40001` serialization. По коду решают, повторять или нет —
файл 04.

## LISTEN/NOTIFY: база будит приложение

```python
# Одна сторона (в транзакции записи):
con.execute("SELECT pg_notify('readings', %s)", (str(device_id),))

# Другая сторона: отдельное соединение вне пула, слушает канал
with psycopg.connect(dsn, autocommit=True) as con:
    con.execute("LISTEN readings")
    for notify in con.notifies(timeout=30):
        print("новое измерение устройства", notify.payload)
```

Годится как лёгкий сигнал «есть новые данные» без опроса по
таймеру. Не очередь: слушатель был отключён — уведомления
потеряны. Важные события хранят таблицей, NOTIFY только будит.
