"""Учёт подписчиков Telegram-бота avto-diagnost в SQLite.

Здесь только данные и статистика, без Telegram и без модели: модуль
легко тестировать и использовать из CLI. Время в базе хранится в UTC
(ISO-8601), границы суток и месяца для лимитов считаются в часовом
поясе из конфига (по умолчанию Europe/Minsk).
"""
import json
import sqlite3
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
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self._init_schema()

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
            """)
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
    def log_request(self, chat_id, question, methods, status, error="",
                    latency_ms=None, answer_chars=None, prompt_tokens=None,
                    eval_tokens=None, model="", now=None):
        now = now or utcnow()
        cur = self.conn.execute(
            """INSERT INTO requests
               (ts, chat_id, question, methods, status, error, latency_ms,
                answer_chars, prompt_tokens, eval_tokens, model)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (_iso(now), int(chat_id), question or "",
             json.dumps(list(methods or []), ensure_ascii=False),
             status, (error or "")[:500], latency_ms, answer_chars,
             prompt_tokens, eval_tokens, model or ""))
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
        method_counts = {}
        for row in self.conn.execute(
                "SELECT methods FROM requests WHERE methods != '[]'"):
            try:
                for name in json.loads(row["methods"]):
                    method_counts[name] = method_counts.get(name, 0) + 1
            except (ValueError, TypeError):
                continue
        top_methods = sorted(method_counts.items(),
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
            "top_methods": top_methods,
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
