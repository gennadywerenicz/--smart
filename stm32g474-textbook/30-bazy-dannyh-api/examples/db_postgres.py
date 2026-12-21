#!/usr/bin/env python3
"""PostgreSQL API копипастом: psycopg 3, пул, телеметрия.

Установка драйвера (Debian):
    sudo apt install python3-psycopg python3-psycopg-pool
  или в venv:
    pip install "psycopg[binary,pool]"

Подключение — только из окружения, пароль в код не пишем:
    export DATABASE_URL='postgresql://user:pass@localhost:5432/mydb'
    python3 db_postgres.py            # демо на живом сервере
    python3 db_postgres.py --selftest # проверка без сервера и драйвера

Отличия от SQLite, на которых спотыкаются:
  * плейсхолдер %s, а не ?  (и %% для буквального процента);
  * id новой строки — RETURNING id, lastrowid здесь нет;
  * время — TIMESTAMPTZ, драйвер отдаёт datetime с зоной;
  * соединение дорогое (процесс на сервере) — нужен пул;
  * ошибка внутри транзакции отравляет её до rollback:
    продолжать запросы в той же транзакции нельзя.
"""

import os       # environ: DATABASE_URL из окружения
import re       # регулярки: прятать пароль в DSN для лога
import sys      # argv
import time     # sleep между повторами транзакции
from collections.abc import Callable  # тип «функция» для retry-обёртки
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS devices (
    id   BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    name TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS readings (
    id        BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    device_id BIGINT NOT NULL REFERENCES devices(id),
    ts        TIMESTAMPTZ NOT NULL,
    temp_c    DOUBLE PRECISION NOT NULL,
    note      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_readings_device_ts
    ON readings(device_id, ts);
"""

# SQLSTATE-коды, при которых повтор ВСЕЙ транзакции имеет смысл:
# 40001 serialization_failure, 40P01 deadlock_detected.
RETRYABLE_SQLSTATES = {"40001", "40P01"}


def redact_dsn(dsn: str) -> str:
    """DSN без пароля — для лога и сообщений об ошибке."""
    return re.sub(r"(://[^:/@]+):[^@]*@", r"\1:***@", dsn)


def is_retryable(sqlstate: str | None) -> bool:
    """Повторять можно только конфликт транзакций, а не всё подряд:
    повтор INSERT после обрыва сети может задвоить данные, если
    сервер успел закоммитить, а ответ потерялся."""
    return sqlstate in RETRYABLE_SQLSTATES


def run_with_retry(fn: Callable[[], Any], attempts: int = 3,
                   base_delay: float = 0.05) -> Any:
    """Выполнить fn (целую транзакцию!) с повтором при deadlock/
    serialization. fn обязана сама открывать соединение из пула
    и делать всю работу заново — повторять пол-транзакции нельзя."""
    for attempt in range(attempts):
        try:
            return fn()
        except Exception as exc:  # psycopg.Error, но драйвер может отсутствовать
            sqlstate = getattr(exc, "sqlstate", None)
            if not is_retryable(sqlstate) or attempt == attempts - 1:
                raise
            time.sleep(base_delay * (2 ** attempt))  # 50, 100, 200 мс
    raise AssertionError("недостижимо")


def make_pool(dsn: str, min_size: int = 1, max_size: int = 10):
    """Пул соединений psycopg_pool.

    Размер пула — не «чем больше, тем лучше»: каждое соединение —
    процесс на сервере (~5-10 МБ). Для приложения на одном ПК
    5-10 хватает; 100 соединений от одного клиента только
    устроят очередь внутри PostgreSQL.
    """
    from psycopg_pool import ConnectionPool  # импорт здесь: selftest без драйвера
    from psycopg.rows import dict_row        # строки словарями
    return ConnectionPool(
        dsn,
        min_size=min_size,
        max_size=max_size,
        timeout=10,                 # ждать свободное соединение не вечно
        kwargs={"row_factory": dict_row,
                "connect_timeout": 5},  # и подключаться не вечно
    )


def init_schema(pool) -> None:
    with pool.connection() as con:      # взяли из пула — вернётся сам
        with con.cursor() as cur:
            cur.execute(SCHEMA)
        # выход из with connection() = commit; исключение = rollback


def add_device(pool, name: str) -> int:
    """INSERT ... RETURNING id — id одной операцией, без гонок."""
    with pool.connection() as con:
        row = con.execute(
            "INSERT INTO devices(name) VALUES (%s) RETURNING id",
            (name,),
        ).fetchone()
    return row["id"]


def add_reading(pool, device_id: int, ts_iso: str,
                temp_c: float, note: str = "") -> int:
    with pool.connection() as con:
        row = con.execute(
            "INSERT INTO readings(device_id, ts, temp_c, note)"
            " VALUES (%s, %s, %s, %s) RETURNING id",
            (device_id, ts_iso, temp_c, note),
        ).fetchone()
    return row["id"]


def add_readings_batch(pool, rows: list[tuple[int, str, float, str]]) -> int:
    """Пакет: executemany для тысяч, COPY — для десятков тысяч и выше.

    Здесь COPY: самый быстрый штатный путь загрузки в PostgreSQL,
    на порядок быстрее построчных INSERT.
    """
    with pool.connection() as con:
        with con.cursor() as cur:
            with cur.copy(
                "COPY readings(device_id, ts, temp_c, note) FROM STDIN"
            ) as copy:
                for row in rows:
                    copy.write_row(row)
    return len(rows)


def latest(pool, device_id: int, limit: int = 10) -> list[dict]:
    with pool.connection() as con:
        return con.execute(
            "SELECT ts, temp_c, note FROM readings"
            " WHERE device_id = %s ORDER BY ts DESC LIMIT %s",
            (device_id, limit),
        ).fetchall()


def avg_temp(pool, device_id: int, since_iso: str) -> float | None:
    with pool.connection() as con:
        row = con.execute(
            "SELECT AVG(temp_c) AS avg_c, COUNT(*) AS n FROM readings"
            " WHERE device_id = %s AND ts >= %s",
            (device_id, since_iso),
        ).fetchone()
    return row["avg_c"] if row["n"] else None


def upsert_device(pool, name: str) -> int:
    """INSERT или вернуть существующий: ON CONFLICT вместо
    «сначала SELECT, потом INSERT» с гонкой между ними."""
    with pool.connection() as con:
        row = con.execute(
            "INSERT INTO devices(name) VALUES (%s)"
            " ON CONFLICT (name) DO UPDATE SET name = EXCLUDED.name"
            " RETURNING id",
            (name,),
        ).fetchone()
    return row["id"]


def selftest() -> int:
    """Без сервера: редакция DSN, классификатор повторов, retry-логика,
    проверка, что в SQL нет f-строк с подстановкой значений."""
    checks = 0

    def ok(cond: bool, label: str) -> None:
        nonlocal checks
        assert cond, label
        checks += 1

    ok(redact_dsn("postgresql://hen:secret@localhost:5432/db")
       == "postgresql://hen:***@localhost:5432/db", "пароль спрятан")
    ok(redact_dsn("postgresql://hen@localhost/db")
       == "postgresql://hen@localhost/db", "DSN без пароля не тронут")

    ok(is_retryable("40001") and is_retryable("40P01"),
       "serialization и deadlock повторяемы")
    ok(not is_retryable("23505"), "unique violation не повторяем")
    ok(not is_retryable(None), "обрыв сети сам по себе не повторяем")

    # Retry: падает дважды с deadlock, на третий — успех.
    class FakeDeadlock(Exception):
        sqlstate = "40P01"

    calls = {"n": 0}

    def flaky() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise FakeDeadlock()
        return "ok"

    ok(run_with_retry(flaky, base_delay=0.001) == "ok"
       and calls["n"] == 3, "retry довёл до успеха с третьей попытки")

    # Неповторяемая ошибка пробрасывается сразу, без повторов.
    calls["n"] = 0

    def broken() -> None:
        calls["n"] += 1
        raise ValueError("не про базу")

    try:
        run_with_retry(broken, base_delay=0.001)
        ok(False, "ValueError должна проброситься")
    except ValueError:
        ok(calls["n"] == 1, "неповторяемая ошибка — одна попытка")

    # В исходнике этого файла SQL не собирается f-строками:
    # ищем вызов execute с f-строкой аргументом — таких быть не должно.
    src = open(__file__, encoding="utf-8").read()
    bad = "execute(" + "f"  # собираем по частям, чтобы не найти самих себя
    ok(bad + '"' not in src and bad + "'" not in src,
       "нет SQL через f-строки")

    print(f"db_postgres selftest: {checks}/{checks} OK "
          f"(сервер и драйвер не проверялись)")
    return 0


def demo() -> int:
    dsn = os.environ.get("DATABASE_URL")
    if not dsn:
        print("Нет DATABASE_URL. Пример:\n"
              "  export DATABASE_URL="
              "'postgresql://user:pass@localhost:5432/mydb'\n"
              "  python3 db_postgres.py")
        return 2
    print("Подключаюсь к", redact_dsn(dsn))
    pool = make_pool(dsn)
    try:
        init_schema(pool)
        dev = upsert_device(pool, "kirpich-1")
        add_reading(pool, dev, "2026-12-21T12:00:00Z", 21.5, "демо")
        add_readings_batch(pool, [
            (dev, "2026-12-21T12:01:00Z", 22.0, "пакет COPY"),
            (dev, "2026-12-21T12:02:00Z", 23.0, ""),
        ])
        for row in latest(pool, dev, 5):
            print(row["ts"], row["temp_c"], row["note"])
        print("средняя:", avg_temp(pool, dev, "2026-12-21T00:00:00Z"))
    finally:
        pool.close()
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--selftest":
        raise SystemExit(selftest())
    raise SystemExit(demo())
