"""Telegram-бот avto-diagnost: long polling на чистом stdlib.

Доступ только авторизованным подписчикам из SQLite (avto.bot_store),
ответы даёт локальная модель по методикам (avto.bot_answer).
Администратор определяется только chat_id из конфига; команды админа
от остальных молча не выполняются как админские, а получают отказ.
Токен в логи не пишется.
"""
import json
import logging
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone

from avto.bot_answer import OllamaError

log = logging.getLogger("avto-diagnost-bot")

CREDIT = "Идея: Геннадий Веренич · Реализация: Muse"


class TelegramError(Exception):
    pass


class TelegramClient:
    """Минимальный клиент Bot API: getUpdates и sendMessage."""

    def __init__(self, token, opener=None, api_base="https://api.telegram.org"):
        self._token = token
        self._opener = opener or urllib.request.urlopen
        self.api_base = api_base.rstrip("/")

    def _call(self, method, payload, timeout=35):
        url = f"{self.api_base}/bot{self._token}/{method}"
        request = urllib.request.Request(
            url, data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"}, method="POST")
        try:
            with self._opener(request, timeout=timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", "replace")[:300]
            except Exception:
                pass
            # Токен в URL, в ошибку его не кладём.
            raise TelegramError(
                f"Telegram {method}: HTTP {exc.code} {detail}") from exc
        except (urllib.error.URLError, TimeoutError, OSError,
                ValueError) as exc:
            raise TelegramError(f"Telegram {method}: {exc}") from exc
        if not data.get("ok"):
            raise TelegramError(
                f"Telegram {method}: {data.get('description', data)}")
        return data.get("result")

    def get_updates(self, offset=None, timeout=25):
        payload = {"timeout": timeout,
                   "allowed_updates": ["message"]}
        if offset is not None:
            payload["offset"] = offset
        return self._call("getUpdates", payload, timeout=timeout + 10) or []

    def send_message(self, chat_id, text):
        """Отправить текст кусками до лимита Telegram 4096 символов."""
        sent = []
        for chunk in split_message(text):
            sent.append(self._call(
                "sendMessage",
                {"chat_id": chat_id, "text": chunk,
                 "disable_web_page_preview": True}))
        return sent


def split_message(text, limit=4000):
    text = text or ""
    if len(text) <= limit:
        return [text]
    chunks = []
    rest = text
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = rest.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        chunks.append(rest[:cut].rstrip())
        rest = rest[cut:].lstrip()
    if rest:
        chunks.append(rest)
    return chunks


def _fmt_dt(iso_text):
    if not iso_text:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_text)
    except ValueError:
        return iso_text
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone().strftime("%Y-%m-%d %H:%M")


def _fmt_limit(used, limit):
    return f"{used}/без лимита" if not limit else f"{used}/{limit}"


class BotApp:
    """Обработка одного update. sender(chat_id, text) — отправка ответа."""

    def __init__(self, config, store, engine, sender):
        self.config = config
        self.store = store
        self.engine = engine
        self.sender = sender
        self.admin_id = int(config.get("admin_chat_id") or 0)
        self.max_question = int(config.get("max_question_chars") or 2000)

    # -- вход ---------------------------------------------------------------
    def handle_update(self, update):
        message = (update or {}).get("message") or {}
        chat = message.get("chat") or {}
        user = message.get("from") or {}
        text = (message.get("text") or "").strip()
        chat_id = chat.get("id")
        user_id = user.get("id")
        if chat_id is None or user_id is None or not text:
            return
        name = " ".join(x for x in (user.get("first_name"),
                                    user.get("last_name")) if x)
        username = user.get("username") or ""
        self.store.touch_subscriber(user_id, name=name, username=username)
        try:
            reply = self.dispatch(user_id, name, username, text)
        except Exception:  # бот не должен падать от одного сообщения
            log.exception("Ошибка обработки сообщения user=%s", user_id)
            reply = ("Внутренняя ошибка бота. Попробуй ещё раз позже; "
                     "если повторится, сообщи администратору.")
        if reply:
            self.sender(chat_id, reply)

    def dispatch(self, user_id, name, username, text):
        command, _, arg = text.partition(" ")
        command = command.split("@")[0].lower()
        arg = arg.strip()
        is_admin = bool(self.admin_id) and user_id == self.admin_id

        if command in ("/start", "/help", "помощь"):
            return self._help(user_id, is_admin)
        if command in ("/my", "/mystats", "/остаток"):
            return self._my(user_id)
        if command in ("/grant", "/revoke", "/extend", "/list",
                       "/users", "/stats", "/user", "/recent"):
            if command == "/stats" and not is_admin:
                return self._my(user_id)
            if not is_admin:
                return "Эта команда только для администратора."
            return self._admin(command, arg)
        if command == "/ask":
            question = arg
        elif command.startswith("/"):
            return ("Не знаю такую команду. /help — помощь, вопрос по "
                    "неисправности пиши обычным текстом.")
        else:
            question = text
        return self._ask(user_id, question)

    # -- тексты ---------------------------------------------------------------
    def _help(self, user_id, is_admin):
        state, sub = self.store.access_state(user_id)
        lines = [
            "avto-diagnost: диагностика авто по шагам локальным ИИ.",
            f"Твой Telegram ID: {user_id}",
        ]
        if state == "active":
            lines.append(
                f"Доступ активен: тариф «{sub['plan']}», до "
                f"{_fmt_dt(sub['expires_at'])}.")
            lines.append(
                "Напиши жалобу обычным текстом: машина, год, двигатель, "
                "что происходит, коды ошибок и что уже проверял цифрами. "
                "Ответ будет по шагам: что проверить, норма, что "
                "исключает, следующий шаг.")
            lines.append("/my — твой остаток и статистика.")
        else:
            lines.append(self._denied_text(user_id, state, sub))
        if is_admin:
            lines += [
                "",
                "Команды администратора:",
                "/grant <id> <дней> <тариф> [имя] — дать/продлить доступ",
                "/revoke <id> — забрать доступ",
                "/extend <id> <дней> — продлить",
                "/list — подписчики",
                "/stats — общая статистика; /stats <id> — по подписчику",
                "/user <id> — карточка подписчика",
                "/recent [N] — последние вопросы (приватность: вопросы "
                "видны администратору)",
                "Тарифы: " + ", ".join(sorted(self.store.plans)),
            ]
        lines.append(CREDIT)
        return "\n".join(lines)

    def _denied_text(self, user_id, state, sub):
        contact = self.config.get("support_contact") or ""
        how = (f"За доступом напиши администратору {contact}, "
               if contact else "За доступом обратись к администратору, ")
        if state == "expired":
            return (f"Срок доступа истёк {_fmt_dt(sub['expires_at'])}. "
                    + how + f"сообщи свой Telegram ID: {user_id}.")
        if state == "revoked":
            return ("Доступ отозван администратором. " + how +
                    f"сообщи свой Telegram ID: {user_id}.")
        return ("Доступ только для авторизованных подписчиков. " + how +
                f"сообщи свой Telegram ID: {user_id}.")

    def _my(self, user_id):
        state, sub = self.store.access_state(user_id)
        if sub is None:
            return self._denied_text(user_id, state, sub)
        stats = self.store.user_stats(user_id)
        used = stats["usage"]
        lines = [
            f"Тариф: {sub['plan']}",
            f"Доступ: {'активен' if state == 'active' else state}, "
            f"до {_fmt_dt(sub['expires_at'])}",
            "Запросов сегодня: "
            + _fmt_limit(used["today"], sub["daily_limit"]),
            "Запросов в месяце: "
            + _fmt_limit(used["month"], sub["monthly_limit"]),
            f"Всего запросов в журнал: {stats['requests_total']}, "
            f"успешных ответов: {stats['ok']}",
        ]
        if stats["last_ts"]:
            lines.append(f"Последний запрос: {_fmt_dt(stats['last_ts'])}")
        return "\n".join(lines)

    # -- вопрос подписчика ----------------------------------------------------
    def _ask(self, user_id, question):
        question = (question or "").strip()
        state, sub = self.store.access_state(user_id)
        if state != "active":
            # Материалы неавторизованным не раскрываем и в журнал
            # вопросов их текст не кладём, только факт отказа.
            self.store.log_request(user_id, "", [], "denied",
                                   error=state)
            return self._denied_text(user_id, state, sub)
        if len(question) < 5:
            return ("Опиши неисправность подробнее: машина, год, "
                    "двигатель, жалоба, коды ошибок, что уже проверял.")
        if len(question) > self.max_question:
            return (f"Вопрос длиннее {self.max_question} символов. "
                    "Сократи до жалобы, кодов ошибок и цифр измерений.")
        limit_reason = self.store.check_limit(sub)
        if limit_reason:
            self.store.log_request(user_id, question, [], "rate_limited",
                                   error=limit_reason)
            return limit_reason
        started = time.monotonic()
        try:
            result = self.engine.answer(question)
        except OllamaError as exc:
            latency = int((time.monotonic() - started) * 1000)
            self.store.log_request(
                user_id, question, [], "model_error", error=str(exc),
                latency_ms=latency,
                model=getattr(self.engine.ollama, "model", ""))
            log.warning("Ollama недоступна для user=%s: %s", user_id, exc)
            return ("Локальная модель сейчас недоступна, ответ дать не "
                    "могу. Попробуй позже; запрос записан в журнал, "
                    "лимит за него потрачен как за попытку ответа.")
        self.store.log_request(
            user_id, question, result["methods"], result["status"],
            latency_ms=result["latency_ms"],
            answer_chars=len(result["text"]),
            prompt_tokens=result["prompt_tokens"],
            eval_tokens=result["eval_tokens"], model=result["model"])
        return result["text"]

    # -- команды администратора ------------------------------------------------
    def _admin(self, command, arg):
        parts = arg.split()
        try:
            if command == "/grant":
                if len(parts) < 3:
                    return ("Формат: /grant <id> <дней> <тариф> [имя]. "
                            "Тарифы: " + ", ".join(sorted(self.store.plans)))
                chat_id, days, plan = int(parts[0]), int(parts[1]), parts[2]
                name = " ".join(parts[3:])
                sub = self.store.grant(chat_id, days, plan=plan, name=name)
                return (f"Доступ выдан: id {chat_id}, тариф {sub['plan']}, "
                        f"до {_fmt_dt(sub['expires_at'])}, лимиты "
                        f"{sub['daily_limit']}/сутки, "
                        f"{sub['monthly_limit']}/месяц "
                        f"(0 = без лимита).")
            if command == "/revoke":
                chat_id = int(parts[0])
                if self.store.revoke(chat_id):
                    return f"Доступ отозван: id {chat_id}."
                return f"Подписчика id {chat_id} нет в учёте."
            if command == "/extend":
                chat_id, days = int(parts[0]), int(parts[1])
                sub = self.store.extend(chat_id, days)
                if sub is None:
                    return f"Подписчика id {chat_id} нет в учёте."
                return (f"Продлено: id {chat_id}, доступ до "
                        f"{_fmt_dt(sub['expires_at'])}.")
            if command in ("/list", "/users"):
                return self._list()
            if command == "/user":
                return self._user_card(int(parts[0]))
            if command == "/stats":
                if parts:
                    return self._user_card(int(parts[0]))
                return self._stats()
            if command == "/recent":
                limit = int(parts[0]) if parts else 10
                return self._recent(max(1, min(limit, 50)))
        except (ValueError, IndexError) as exc:
            return f"Не понял команду: {exc}. /help — формат команд."
        return "Не знаю такую команду администратора."

    def _list(self):
        subs = self.store.list_subscribers(limit=50)
        if not subs:
            return "Подписчиков пока нет. /grant <id> <дней> <тариф> [имя]"
        lines = [f"Подписчики ({len(subs)}):"]
        for sub in subs:
            state, _ = self.store.access_state(sub["chat_id"])
            used = self.store.usage(sub["chat_id"])
            lines.append(
                f"{sub['chat_id']} | {sub['name'] or sub['username'] or '—'}"
                f" | {sub['plan']} | {state} | до "
                f"{_fmt_dt(sub['expires_at'])} | сегодня {used['today']}, "
                f"месяц {used['month']}")
        return "\n".join(lines)

    def _user_card(self, chat_id):
        stats = self.store.user_stats(chat_id)
        sub = stats["subscriber"]
        if sub is None:
            return f"Подписчика id {chat_id} нет в учёте."
        state, _ = self.store.access_state(chat_id)
        used = stats["usage"]
        return "\n".join([
            f"Подписчик {chat_id}: {sub['name'] or '—'}"
            + (f" (@{sub['username']})" if sub["username"] else ""),
            f"Тариф: {sub['plan']}, состояние: {state}",
            f"Выдан: {_fmt_dt(sub['granted_at'])}, до: "
            f"{_fmt_dt(sub['expires_at'])}",
            "Сегодня: " + _fmt_limit(used["today"], sub["daily_limit"]),
            "Месяц: " + _fmt_limit(used["month"], sub["monthly_limit"]),
            f"Всего в журнале: {stats['requests_total']}, успешных: "
            f"{stats['ok']}",
            f"Токены модели: вход {stats['prompt_tokens']}, "
            f"выход {stats['eval_tokens']}",
            f"Последний запрос: {_fmt_dt(stats['last_ts'])}",
        ])

    def _stats(self):
        stats = self.store.stats()

        def line(title, data):
            latency = (f", средняя задержка {data['avg_latency_ms']} мс"
                       if data["avg_latency_ms"] else "")
            return (f"{title}: запросов {data['total']}, успешных "
                    f"{data['ok']}, отказов/уточнений {data['refused']}, "
                    f"пользователей {data['users']}{latency}, токены "
                    f"{data['prompt_tokens']}+{data['eval_tokens']}")

        lines = [
            "Статистика avto-diagnost-бота",
            f"Подписчиков: {stats['subscribers_active']} активных из "
            f"{stats['subscribers_total']}",
            line("Сегодня", stats["today"]),
            line("Месяц", stats["month"]),
            line("Всего", stats["all"]),
        ]
        if stats["top_users"]:
            lines.append("Топ подписчиков:")
            for user in stats["top_users"]:
                lines.append(
                    f"  {user['chat_id']} {user['name'] or ''} "
                    f"({user['plan'] or '—'}): {user['requests']}")
        if stats["top_methods"]:
            lines.append("Топ методик/тем:")
            for name, count in stats["top_methods"]:
                lines.append(f"  {count} — {name}")
        return "\n".join(lines)

    def _recent(self, limit):
        rows = self.store.recent_questions(limit)
        if not rows:
            return "Журнал запросов пуст."
        lines = ["Последние запросы (вопросы видны администратору):"]
        for row in rows:
            question = (row["question"] or "—").replace("\n", " ")[:160]
            lines.append(
                f"{_fmt_dt(row['ts'])} | {row['chat_id']} | "
                f"{row['status']} | {question}")
        return "\n".join(lines)


def run_polling(config, store, engine, client=None, stop_after=None):
    """Long polling. offset хранится в SQLite, рестарт не повторяет ответы."""
    client = client or TelegramClient(config["telegram_token"])
    app = BotApp(config, store, engine, sender=client.send_message)
    offset = store.get_meta("telegram_offset")
    offset = int(offset) if offset else None
    handled = 0
    backoff = 1
    log.info("Бот запущен: long polling, модель %s",
             config.get("ollama_model"))
    while True:
        try:
            updates = client.get_updates(offset=offset, timeout=25)
            backoff = 1
        except TelegramError as exc:
            log.warning("getUpdates: %s; повтор через %s с", exc, backoff)
            time.sleep(backoff)
            backoff = min(backoff * 2, 60)
            continue
        for update in updates:
            update_id = update.get("update_id")
            app.handle_update(update)
            if update_id is not None:
                offset = int(update_id) + 1
                store.set_meta("telegram_offset", offset)
            handled += 1
            if stop_after is not None and handled >= stop_after:
                return handled
