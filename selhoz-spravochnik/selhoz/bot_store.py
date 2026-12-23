"""Учёт подписчиков Telegram-бота selhoz-spravochnik в SQLite.

Здесь только данные и статистика, без Telegram и без модели: модуль
легко тестировать и использовать из CLI. Время в базе хранится в UTC
(ISO-8601), границы суток и месяца для лимитов считаются в часовом
поясе из конфига (по умолчанию Europe/Minsk).
"""
import functools
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
except ImportError:  # pragma: no cover - Python < 3.9
    ZoneInfo = None

DEFAULT_PLANS = {
    "trial": {"daily_limit": 10, "monthly_limit": 100},
    "basic": {"daily_limit": 30, "monthly_limit": 500},
    "pro": {"daily_limit": 100, "monthly_limit": 2000},
    "unlimited": {"daily_limit": 0, "monthly_limit": 0},  # 0 = без лимита
}

# Статусы, которые тратят лимит подписчика. Отказ по лимиту, отказ по
# политике и запрос уточнений лимит не тратят, но в журнал пишутся.
COUNTED_STATUSES = ("ok", "model_error")


def utcnow():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat(timespec="seconds")


def _parse(text):
    if not text:
        return None
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


class BotStore:
    """Подписчики, журнал запросов, статистика, служебные метки."""

    def __init__(self, db_path, plans=None, tz_name="Europe/Minsk"):
        self.db_path = Path(db_path)
        self.plans = plans or DEFAULT_PLANS
        self.tz_name = tz_name
        if self.db_path.parent and str(self.db_path.parent) != "":
            self.db_path.parent.mkdir(parents=True, exist_ok=True)
        # Очередь бота обрабатывает подписчиков в нескольких потоках:
        # соединение общее, доступ к нему сериализуется RLock, модель
        # при этом вызывается вне хранилища и подписчики не ждут друг
        # друга на базе.
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(str(self.db_path),
                                    check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA busy_timeout=5000")
        self._init_schema()
        self._wrap_threadsafe()

    def _wrap_threadsafe(self):
        # Только методы класса: self.conn тоже callable (shortcut
        # sqlite3), его оборачивать нельзя.
        for name in dir(type(self)):
            if name.startswith("_"):
                continue
            attr = getattr(self, name)
            if not callable(attr):
                continue

            def make_wrapper(func):
                @functools.wraps(func)
                def wrapper(*args, **kwargs):
                    with self._lock:
                        return func(*args, **kwargs)
                return wrapper

            setattr(self, name, make_wrapper(attr))

    def close(self):
        self.conn.close()

    def _init_schema(self):
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS subscribers (
                chat_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                username TEXT NOT NULL DEFAULT '',
                plan TEXT NOT NULL DEFAULT 'basic',
                daily_limit INTEGER NOT NULL DEFAULT 0,
                monthly_limit INTEGER NOT NULL DEFAULT 0,
                granted_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                revoked_at TEXT,
                note TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS requests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                chat_id INTEGER NOT NULL,
                question TEXT NOT NULL,
                methods TEXT NOT NULL DEFAULT '[]',
                status TEXT NOT NULL,
                error TEXT NOT NULL DEFAULT '',
                latency_ms INTEGER,
                answer_chars INTEGER,
                prompt_tokens INTEGER,
                eval_tokens INTEGER,
                model TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_requests_ts ON requests(ts);
            CREATE INDEX IF NOT EXISTS idx_requests_chat
                ON requests(chat_id, ts);
            CREATE TABLE IF NOT EXISTS meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS cases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                chat_id INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                language TEXT NOT NULL DEFAULT 'ru',
                intake TEXT NOT NULL DEFAULT '{}',
                pending_field TEXT NOT NULL DEFAULT '',
                current_step INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                closed_at TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_cases_chat
                ON cases(chat_id, status, id);
            CREATE TABLE IF NOT EXISTS case_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id INTEGER NOT NULL REFERENCES cases(id),
                ts TEXT NOT NULL,
                role TEXT NOT NULL,
                text TEXT NOT NULL DEFAULT '',
                result TEXT NOT NULL DEFAULT '',
                request_id INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_case_steps_case
                ON case_steps(case_id, id);
            CREATE TABLE IF NOT EXISTS ratings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                chat_id INTEGER NOT NULL,
                case_id INTEGER,
                request_id INTEGER,
                score INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS escalations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                chat_id INTEGER NOT NULL,
                case_id INTEGER,
                reason TEXT NOT NULL DEFAULT '',
                context TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open',
                closed_at TEXT,
                admin_note TEXT NOT NULL DEFAULT ''
            );
            CREATE INDEX IF NOT EXISTS idx_escalations_status
                ON escalations(status, id);
            """)
        # Миграция старых баз: журнал запросов связывается с кейсом.
        columns = {row[1] for row in
                   self.conn.execute("PRAGMA table_info(requests)")}
        if "case_id" not in columns:
            self.conn.execute(
                "ALTER TABLE requests ADD COLUMN case_id INTEGER")
        self.conn.commit()

    # -- часовой пояс и границы периодов -----------------------------------
    def _tz(self):
        if ZoneInfo is not None:
            try:
                return ZoneInfo(self.tz_name)
            except Exception:
                pass
        return timezone.utc

    def period_bounds(self, now=None):
        """Начало текущих суток и месяца в UTC для лимитов и статистики."""
        now = now or utcnow()
        local = now.astimezone(self._tz())
        day_start = local.replace(hour=0, minute=0, second=0, microsecond=0)
        month_start = day_start.replace(day=1)
        return (_iso(day_start.astimezone(timezone.utc)),
                _iso(month_start.astimezone(timezone.utc)))

    # -- подписчики ---------------------------------------------------------
    def grant(self, chat_id, days, plan="basic", name="", username="",
              note="", now=None):
        if plan not in self.plans:
            raise ValueError(
                f"Неизвестный тариф «{plan}». Есть: "
                + ", ".join(sorted(self.plans)))
        days = int(days)
        if days <= 0:
            raise ValueError("Срок доступа должен быть больше нуля дней")
        now = now or utcnow()
        limits = self.plans[plan]
        existing = self.get_subscriber(chat_id)
        if existing and existing["active"] and \
                _parse(existing["expires_at"]) > now:
            expires = _parse(existing["expires_at"]) + timedelta(days=days)
            granted = existing["granted_at"]
        else:
            expires = now + timedelta(days=days)
            granted = _iso(now)
        self.conn.execute(
            """INSERT INTO subscribers
               (chat_id, name, username, plan, daily_limit, monthly_limit,
                granted_at, expires_at, active, revoked_at, note)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, NULL, ?)
               ON CONFLICT(chat_id) DO UPDATE SET
                 name=CASE WHEN excluded.name != '' THEN excluded.name
                           ELSE subscribers.name END,
                 username=CASE WHEN excluded.username != ''
                               THEN excluded.username
                               ELSE subscribers.username END,
                 plan=excluded.plan,
                 daily_limit=excluded.daily_limit,
                 monthly_limit=excluded.monthly_limit,
                 granted_at=excluded.granted_at,
                 expires_at=excluded.expires_at,
                 active=1, revoked_at=NULL,
                 note=CASE WHEN excluded.note != '' THEN excluded.note
                           ELSE subscribers.note END""",
            (int(chat_id), name or "", username or "", plan,
             int(limits.get("daily_limit", 0)),
             int(limits.get("monthly_limit", 0)),
             granted, _iso(expires), note or ""))
        self.conn.commit()
        return self.get_subscriber(chat_id)

    def revoke(self, chat_id, now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            "UPDATE subscribers SET active=0, revoked_at=? WHERE chat_id=?",
            (_iso(now), int(chat_id)))
        self.conn.commit()
        return cur.rowcount > 0

    def extend(self, chat_id, days, now=None):
        sub = self.get_subscriber(chat_id)
        if sub is None:
            return None
        now = now or utcnow()
        base = max(_parse(sub["expires_at"]), now)
        expires = base + timedelta(days=int(days))
        self.conn.execute(
            "UPDATE subscribers SET expires_at=?, active=1, revoked_at=NULL "
            "WHERE chat_id=?", (_iso(expires), int(chat_id)))
        self.conn.commit()
        return self.get_subscriber(chat_id)

    def get_subscriber(self, chat_id):
        row = self.conn.execute(
            "SELECT * FROM subscribers WHERE chat_id=?",
            (int(chat_id),)).fetchone()
        return dict(row) if row else None

    def touch_subscriber(self, chat_id, name="", username=""):
        """Обновить имя/username из Telegram, доступ не трогать."""
        if not name and not username:
            return
        self.conn.execute(
            """UPDATE subscribers SET
                 name=CASE WHEN ? != '' THEN ? ELSE name END,
                 username=CASE WHEN ? != '' THEN ? ELSE username END
               WHERE chat_id=?""",
            (name or "", name or "", username or "", username or "",
             int(chat_id)))
        self.conn.commit()

    def list_subscribers(self, limit=100):
        rows = self.conn.execute(
            "SELECT * FROM subscribers ORDER BY active DESC, expires_at "
            "LIMIT ?", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def access_state(self, chat_id, now=None):
        """unknown / revoked / expired / active + запись подписчика."""
        sub = self.get_subscriber(chat_id)
        if sub is None:
            return "unknown", None
        if not sub["active"]:
            return "revoked", sub
        now = now or utcnow()
        if _parse(sub["expires_at"]) <= now:
            return "expired", sub
        return "active", sub

    # -- журнал запросов и лимиты ------------------------------------------
    def log_request(self, chat_id, question, sources, status, error="",
                    latency_ms=None, answer_chars=None, prompt_tokens=None,
                    eval_tokens=None, model="", case_id=None, now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO requests
               (ts, chat_id, question, methods, status, error, latency_ms,
                answer_chars, prompt_tokens, eval_tokens, model, case_id)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (_iso(now), int(chat_id), question or "",
             json.dumps(list(sources or []), ensure_ascii=False),
             status, (error or "")[:500], latency_ms, answer_chars,
             prompt_tokens, eval_tokens, model or "",
             int(case_id) if case_id else None))
        self.conn.commit()
        return cur.lastrowid

    def usage(self, chat_id, now=None):
        day_start, month_start = self.period_bounds(now)
        marks = ",".join("?" for _ in COUNTED_STATUSES)
        row = self.conn.execute(
            f"""SELECT
                  SUM(CASE WHEN ts >= ? THEN 1 ELSE 0 END) AS today,
                  SUM(CASE WHEN ts >= ? THEN 1 ELSE 0 END) AS month,
                  COUNT(*) AS total
                FROM requests
                WHERE chat_id=? AND status IN ({marks})""",
            (day_start, month_start, int(chat_id),
             *COUNTED_STATUSES)).fetchone()
        return {"today": row["today"] or 0, "month": row["month"] or 0,
                "total": row["total"] or 0}

    def check_limit(self, sub, now=None):
        """None, если можно спрашивать; иначе текст причины отказа."""
        used = self.usage(sub["chat_id"], now=now)
        daily = int(sub["daily_limit"] or 0)
        monthly = int(sub["monthly_limit"] or 0)
        if daily and used["today"] >= daily:
            return (f"Дневной лимит тарифа «{sub['plan']}» исчерпан: "
                    f"{used['today']}/{daily}. Завтра лимит обновится.")
        if monthly and used["month"] >= monthly:
            return (f"Месячный лимит тарифа «{sub['plan']}» исчерпан: "
                    f"{used['month']}/{monthly}.")
        return None

    # -- статистика ----------------------------------------------------------
    def _period_stats(self, since_iso):
        marks = ",".join("?" for _ in COUNTED_STATUSES)
        row = self.conn.execute(
            f"""SELECT COUNT(*) AS total,
                       SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS ok,
                       SUM(CASE WHEN status NOT IN ({marks})
                                THEN 1 ELSE 0 END) AS refused,
                       COUNT(DISTINCT chat_id) AS users,
                       AVG(latency_ms) AS avg_latency,
                       SUM(COALESCE(prompt_tokens, 0)) AS prompt_tokens,
                       SUM(COALESCE(eval_tokens, 0)) AS eval_tokens
                FROM requests WHERE ts >= ?""",
            (*COUNTED_STATUSES, since_iso)).fetchone()
        return {
            "total": row["total"] or 0,
            "ok": row["ok"] or 0,
            "refused": row["refused"] or 0,
            "users": row["users"] or 0,
            "avg_latency_ms": (round(row["avg_latency"])
                               if row["avg_latency"] else None),
            "prompt_tokens": row["prompt_tokens"] or 0,
            "eval_tokens": row["eval_tokens"] or 0,
        }

    def stats(self, now=None, top=5):
        now = now or utcnow()
        day_start, month_start = self.period_bounds(now)
        top_users = [dict(r) for r in self.conn.execute(
            """SELECT r.chat_id, COALESCE(s.name, '') AS name,
                      COALESCE(s.plan, '') AS plan, COUNT(*) AS requests
               FROM requests r
               LEFT JOIN subscribers s ON s.chat_id = r.chat_id
               GROUP BY r.chat_id ORDER BY requests DESC LIMIT ?""",
            (int(top),)).fetchall()]
        source_counts = {}
        for row in self.conn.execute(
                "SELECT methods FROM requests WHERE methods != '[]'"):
            try:
                for name in json.loads(row["methods"]):
                    source_counts[name] = source_counts.get(name, 0) + 1
            except (ValueError, TypeError):
                continue
        top_sources = sorted(source_counts.items(),
                             key=lambda kv: (-kv[1], kv[0]))[:top]
        subs = self.conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN active=1 AND expires_at > ?
                               THEN 1 ELSE 0 END) AS active
               FROM subscribers""", (_iso(now),)).fetchone()
        return {
            "today": self._period_stats(day_start),
            "month": self._period_stats(month_start),
            "all": self._period_stats("0000-01-01T00:00:00+00:00"),
            "subscribers_total": subs["total"] or 0,
            "subscribers_active": subs["active"] or 0,
            "top_users": top_users,
            "top_sources": top_sources,
            "cases": self.case_stats(),
            "ratings": self.rating_stats(),
            "escalations": self.escalation_stats(),
        }

    def user_stats(self, chat_id, now=None):
        sub = self.get_subscriber(chat_id)
        used = self.usage(chat_id, now=now)
        row = self.conn.execute(
            """SELECT COUNT(*) AS total,
                      SUM(CASE WHEN status='ok' THEN 1 ELSE 0 END) AS ok,
                      MAX(ts) AS last_ts,
                      SUM(COALESCE(prompt_tokens, 0)) AS prompt_tokens,
                      SUM(COALESCE(eval_tokens, 0)) AS eval_tokens
               FROM requests WHERE chat_id=?""",
            (int(chat_id),)).fetchone()
        return {"subscriber": sub, "usage": used,
                "requests_total": row["total"] or 0,
                "ok": row["ok"] or 0, "last_ts": row["last_ts"],
                "prompt_tokens": row["prompt_tokens"] or 0,
                "eval_tokens": row["eval_tokens"] or 0}

    def recent_questions(self, limit=10):
        """Последние вопросы для админа. Приватность: см. документацию."""
        rows = self.conn.execute(
            """SELECT ts, chat_id, question, status FROM requests
               ORDER BY id DESC LIMIT ?""", (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    # -- кейсы диалога по шагам ----------------------------------------------
    @staticmethod
    def _case_dict(row):
        if row is None:
            return None
        case = dict(row)
        try:
            case["intake"] = json.loads(case.get("intake") or "{}")
        except (ValueError, TypeError):
            case["intake"] = {}
        return case

    def create_case(self, chat_id, language="ru", intake=None,
                    pending_field="", now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO cases
               (chat_id, status, language, intake, pending_field,
                current_step, created_at, updated_at)
               VALUES (?, 'open', ?, ?, ?, 0, ?, ?)""",
            (int(chat_id), language or "ru",
             json.dumps(intake or {}, ensure_ascii=False),
             pending_field or "", _iso(now), _iso(now)))
        self.conn.commit()
        return self.get_case(cur.lastrowid)

    def get_case(self, case_id):
        row = self.conn.execute(
            "SELECT * FROM cases WHERE id=?", (int(case_id),)).fetchone()
        return self._case_dict(row)

    def get_open_case(self, chat_id):
        row = self.conn.execute(
            """SELECT * FROM cases WHERE chat_id=? AND status='open'
               ORDER BY id DESC LIMIT 1""", (int(chat_id),)).fetchone()
        return self._case_dict(row)

    def update_case(self, case_id, intake=None, pending_field=None,
                    language=None, current_step=None, status=None,
                    now=None):
        case = self.get_case(case_id)
        if case is None:
            return None
        now = now or utcnow()
        merged = dict(case["intake"])
        if intake:
            merged.update({k: v for k, v in intake.items()
                           if v not in (None, "")})
        self.conn.execute(
            """UPDATE cases SET intake=?, pending_field=?, language=?,
                 current_step=?, status=?, updated_at=?,
                 closed_at=CASE WHEN ?='closed' THEN ?
                                WHEN ?='open' THEN NULL
                                ELSE closed_at END
               WHERE id=?""",
            (json.dumps(merged, ensure_ascii=False),
             case["pending_field"] if pending_field is None
             else pending_field,
             language or case["language"],
             case["current_step"] if current_step is None
             else int(current_step),
             status or case["status"], _iso(now),
             status or case["status"], _iso(now),
             status or case["status"], int(case_id)))
        self.conn.commit()
        return self.get_case(case_id)

    def close_case(self, case_id, now=None):
        return self.update_case(case_id, status="closed",
                                pending_field="", now=now)

    def add_case_step(self, case_id, role, text, result="",
                      request_id=None, now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO case_steps
               (case_id, ts, role, text, result, request_id)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (int(case_id), _iso(now), role, (text or "")[:8000],
             result or "", int(request_id) if request_id else None))
        self.conn.execute(
            "UPDATE cases SET updated_at=? WHERE id=?",
            (_iso(now), int(case_id)))
        self.conn.commit()
        return cur.lastrowid

    def case_history(self, case_id, limit=50):
        rows = self.conn.execute(
            """SELECT * FROM case_steps WHERE case_id=?
               ORDER BY id DESC LIMIT ?""",
            (int(case_id), int(limit))).fetchall()
        return [dict(r) for r in reversed(rows)]

    def case_stats(self, chat_id=None):
        where = "WHERE chat_id=?" if chat_id else ""
        params = (int(chat_id),) if chat_id else ()
        row = self.conn.execute(
            f"""SELECT COUNT(*) AS total,
                       SUM(CASE WHEN status='open' THEN 1 ELSE 0 END)
                           AS open_cases,
                       SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END)
                           AS closed_cases
                FROM cases {where}""", params).fetchone()
        return {"total": row["total"] or 0,
                "open": row["open_cases"] or 0,
                "closed": row["closed_cases"] or 0}

    # -- оценки и эскалации к админу -----------------------------------------
    def add_rating(self, chat_id, score, case_id=None, request_id=None,
                   now=None):
        score = int(score)
        if score < 1 or score > 5:
            raise ValueError("Оценка должна быть от 1 до 5")
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO ratings (ts, chat_id, case_id, request_id, score)
               VALUES (?, ?, ?, ?, ?)""",
            (_iso(now), int(chat_id),
             int(case_id) if case_id else None,
             int(request_id) if request_id else None, score))
        self.conn.commit()
        return cur.lastrowid

    def rating_stats(self, chat_id=None):
        where = "WHERE chat_id=?" if chat_id else ""
        params = (int(chat_id),) if chat_id else ()
        row = self.conn.execute(
            f"""SELECT COUNT(*) AS total, AVG(score) AS avg_score,
                       SUM(CASE WHEN score>=4 THEN 1 ELSE 0 END) AS good,
                       SUM(CASE WHEN score<=2 THEN 1 ELSE 0 END) AS bad
                FROM ratings {where}""", params).fetchone()
        return {"total": row["total"] or 0,
                "avg": round(row["avg_score"], 2)
                if row["avg_score"] else None,
                "good": row["good"] or 0, "bad": row["bad"] or 0}

    def create_escalation(self, chat_id, reason, case_id=None,
                          context="", now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO escalations
               (ts, chat_id, case_id, reason, context, status)
               VALUES (?, ?, ?, ?, ?, 'open')""",
            (_iso(now), int(chat_id),
             int(case_id) if case_id else None, reason or "",
             (context or "")[:8000]))
        self.conn.commit()
        return self.get_escalation(cur.lastrowid)

    def get_escalation(self, escalation_id):
        row = self.conn.execute(
            "SELECT * FROM escalations WHERE id=?",
            (int(escalation_id),)).fetchone()
        return dict(row) if row else None

    def list_escalations(self, status="open", limit=20):
        if status:
            rows = self.conn.execute(
                """SELECT * FROM escalations WHERE status=?
                   ORDER BY id DESC LIMIT ?""",
                (status, int(limit))).fetchall()
        else:
            rows = self.conn.execute(
                "SELECT * FROM escalations ORDER BY id DESC LIMIT ?",
                (int(limit),)).fetchall()
        return [dict(r) for r in rows]

    def close_escalation(self, escalation_id, admin_note="", now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """UPDATE escalations SET status='closed', closed_at=?,
                 admin_note=? WHERE id=? AND status='open'""",
            (_iso(now), admin_note or "", int(escalation_id)))
        self.conn.commit()
        return cur.rowcount > 0

    def escalation_stats(self, chat_id=None):
        where = "WHERE chat_id=?" if chat_id else ""
        params = (int(chat_id),) if chat_id else ()
        row = self.conn.execute(
            f"""SELECT COUNT(*) AS total,
                       SUM(CASE WHEN status='open' THEN 1 ELSE 0 END)
                           AS open_count,
                       SUM(CASE WHEN status='closed' THEN 1 ELSE 0 END)
                           AS closed_count
                FROM escalations {where}""", params).fetchone()
        return {"total": row["total"] or 0,
                "open": row["open_count"] or 0,
                "closed": row["closed_count"] or 0}

    # -- служебные метки (offset long polling и т.п.) -----------------------
    def get_meta(self, key, default=None):
        row = self.conn.execute(
            "SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_meta(self, key, value):
        self.conn.execute(
            "INSERT INTO meta(key, value) VALUES(?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
            (key, str(value)))
        self.conn.commit()
