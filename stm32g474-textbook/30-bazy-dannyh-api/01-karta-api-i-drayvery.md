# 01. Карта API: драйвер, соединение, курсор, параметры

Короткий ответ: приложение ходит в базу не «в таблицы», а через
драйвер. У Python драйверы устроены одинаково по стандарту
DB-API 2.0 (PEP 249): `connect()` даёт соединение, соединение даёт
курсор, курсор выполняет SQL с параметрами и отдаёт строки.
SQLite-драйвер `sqlite3` встроен в Python. Для PostgreSQL ставят
`psycopg` (версия 3). Всё остальное — пулы, ORM, миграции —
надстройки над этими тремя шагами.

Полная теория баз — модель, нормализация, индексы, транзакции,
NoSQL, Debian-файлы и диагностика — в приложенном скелете
[00-skelet-baz-dannyh.txt](00-skelet-baz-dannyh.txt). Этот модуль —
практическая половина: как этим пользоваться из кода.

## Три объекта

| Объект | Что это | Живёт |
|---|---|---|
| Соединение (connection) | сеанс с базой: транзакция, настройки, замки | долго; дорогое у PostgreSQL — пул |
| Курсор (cursor) | выполнение одного запроса и чтение результата | на запрос |
| Строка (row) | кортеж, словарь или объект — по row_factory | после fetch |

Картина: соединение — телефонный звонок в базу, курсор — один
вопрос внутри звонка. Транзакция принадлежит соединению, а не
курсору: два курсора одного соединения видят одни незакоммиченные
данные, два соединения — нет, пока не commit.

## Драйверы: что ставить

| База | Драйвер Python | Установка на Debian | Плейсхолдер |
|---|---|---|---|
| SQLite | `sqlite3` (стандартный) | ничего | `?` или `:name` |
| PostgreSQL | `psycopg` 3 | `apt install python3-psycopg python3-psycopg-pool` или `pip install "psycopg[binary,pool]"` | `%s` или `%(name)s` |
| PostgreSQL старый код | `psycopg2` | не ставить в новый код | `%s` |
| MySQL/MariaDB | `mysql-connector-python`, `PyMySQL` | pip | `%s` |
| Redis | `redis` | pip / apt `python3-redis` | командный API, не SQL |

Плейсхолдер — место в SQL, куда драйвер подставит значение
безопасно, с экранированием по правилам базы. Разный знак у
SQLite и PostgreSQL — первая ловушка при переносе кода.

## Параметры: единственное правило без исключений

```python
# ПРАВИЛЬНО: значение едет отдельно от текста SQL
cur.execute("SELECT * FROM devices WHERE name = ?", (name,))

# НЕЛЬЗЯ: значение вклеено в текст. Апостроф в имени ломает запрос,
# а специально подобранное имя — это SQL-инъекция.
cur.execute(f"SELECT * FROM devices WHERE name = '{name}'")
```

Почему параметр работает: драйвер передаёт SQL и значения
раздельно (или экранирует по протоколу), база никогда не парсит
значение как код. Имя `x'); DROP TABLE readings; --` ляжет
обычной строкой — в selftest примера это проверено.

Параметром нельзя подставить имя таблицы, столбца или `ASC/DESC`:
параметры — только значения. Динамические имена берут из белого
списка в коде:

```python
ALLOWED_SORT = {"ts", "temp_c"}          # белый список, не ввод юзера
if sort not in ALLOWED_SORT:
    raise ValueError(sort)
sql = f"SELECT ts, temp_c FROM readings ORDER BY {sort}"  # sort из списка
```

## Чтение результата

- `fetchone()` — одна строка или `None`. Для «найти по ключу».
- `fetchall()` — все строки списком. Удобно и опасно: миллион
  строк ляжет в память целиком.
- Итерация по курсору — строки по одной, память не растёт.
  Для больших выборок PostgreSQL есть серверный курсор
  (`cur = con.cursor(name="big")`), он тянет порциями с сервера.
- `row_factory` задаёт форму строки: кортеж по умолчанию,
  `sqlite3.Row` / `dict_row` — доступ по имени столбца
  `row["temp_c"]`. По имени надёжнее: порядок столбцов в SELECT
  поменяется — код не сломается молча.

## Контекстные менеджеры: кто закрывает и кто коммитит

```python
with pool.connection() as con:   # psycopg: commit/rollback + возврат в пул
    with con.cursor() as cur:    # курсор закроется
        cur.execute(...)
```

Ловушка SQLite: `with con:` — это транзакция (commit/rollback),
но соединение НЕ закрывается. Закрытие — `con.close()` или
`contextlib.closing(connect(...))`.

## Типы: что драйвер делает за тебя

| Python | SQLite | PostgreSQL |
|---|---|---|
| `int` | INTEGER | BIGINT |
| `float` | REAL | DOUBLE PRECISION |
| `str` | TEXT | TEXT |
| `bytes` | BLOB | BYTEA |
| `None` | NULL | NULL |
| `bool` | 0/1 | BOOLEAN настоящий |
| `datetime` | строка ISO (сам форматируешь) | TIMESTAMPTZ, драйвер конвертирует |
| `dict`/`list` | JSON текстом сам | JSONB, драйвер конвертирует |
| `Decimal` | нет, храни копейки int | NUMERIC, драйвер отдаёт Decimal |

Деньги float не хранят нигде: 0.1 + 0.2 != 0.3. Копейки целым
числом или NUMERIC в PostgreSQL.

## Куда дальше

- [02-sqlite-kopipast.md](02-sqlite-kopipast.md) — SQLite из кода.
- [03-postgresql-psycopg.md](03-postgresql-psycopg.md) — PostgreSQL и пул.
- [04-pul-tranzakcii-nadezhnost.md](04-pul-tranzakcii-nadezhnost.md) —
  пул цифрами, транзакции, повторы, пакеты.
- [05-orm-migracii-testy.md](05-orm-migracii-testy.md) — ORM честно,
  слой доступа, миграции, тесты.
- [06-lovushki-diagnostika.md](06-lovushki-diagnostika.md) — симптомы.
