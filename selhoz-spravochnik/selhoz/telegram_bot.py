"""Telegram-бот selhoz-spravochnik: long polling на чистом stdlib.

Доступ только авторизованным подписчикам из SQLite (selhoz.bot_store),
ответы даёт локальная модель по справочнику (selhoz.bot_answer):
животные, растения, болезни, препараты, экстренно урожай и поголовье.
Администратор определяется только chat_id из конфига; команды админа
от остальных молча не выполняются как админские, а получают отказ.
Токен в логи не пишется.
"""
import inspect
import json
import logging
import queue
import re
import threading
import time
import urllib.error
import urllib.request
from collections import namedtuple
from datetime import datetime, timezone

from selhoz.bot_answer import OllamaError, detect_language

log = logging.getLogger("selhoz-bot")

CREDIT = "© 2026 Gennady Werenicz · Concept, Creative Direction & Hardware Engineering: Gennady Werenicz · System Architecture & Development: Muse"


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
                   "allowed_updates": ["message", "callback_query"]}
        if offset is not None:
            payload["offset"] = offset
        return self._call("getUpdates", payload, timeout=timeout + 10) or []

    def send_message(self, chat_id, text, reply_markup=None):
        """Отправить текст кусками до лимита Telegram 4096 символов.

        Inline-кнопки вешаются на последний кусок, чтобы подписчик
        видел их под концом ответа, а не в середине.
        """
        sent = []
        chunks = split_message(text)
        for index, chunk in enumerate(chunks):
            payload = {"chat_id": chat_id, "text": chunk,
                       "disable_web_page_preview": True}
            if reply_markup and index == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            sent.append(self._call("sendMessage", payload))
        return sent

    def answer_callback_query(self, callback_query_id, text=""):
        return self._call(
            "answerCallbackQuery",
            {"callback_query_id": callback_query_id, "text": text or ""})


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


Reply = namedtuple("Reply", ["text", "reply_markup"],
                   defaults=[None])

# Шаблон приёма кейса. Порядок вопросов, если подписчик начал /new и
# не дал всё одной строкой.
INTAKE_SEQUENCE = ["subject", "stage", "symptom", "timing", "done"]

INTAKE_QUESTIONS = {
    "ru": {
        "subject": "Новый кейс. Культура или животное? Сорт/порода, если знаешь.",
        "stage": "Возраст или фаза развития? Для животного: беременность/лактация, если относится.",
        "symptom": "Симптом точно: что видно, с каких пор, сколько растений/животных затронуто?",
        "timing": "Условия и сроки: почва/корм, полив, температура, погода или смена корма перед этим?",
        "done": "Что уже делали, каким препаратом/кормом и когда? Если ничего, напиши: ничего. Точную дозу бот не назовёт: этикетка или ветеринар.",
    },
    "en": {
        "subject": "New case. Crop or animal? Variety/breed if known.",
        "stage": "Age or growth stage? For an animal: pregnancy/lactation if relevant.",
        "symptom": "Exact symptom: what you see, since when, how many plants/animals affected?",
        "timing": "Conditions and timing: soil/feed, watering, temperature, weather or feed change before it?",
        "done": "What was already done, with which product/feed and when? If nothing, write: nothing. No exact dose here: label or veterinarian.",
    },
    "pl": {
        "subject": "Nowa sprawa. Uprawa czy zwierzę? Odmiana/rasa, jeśli znana.",
        "stage": "Wiek albo faza rozwoju? Dla zwierzęcia: ciąża/laktacja, jeśli dotyczy.",
        "symptom": "Dokładny objaw: co widać, od kiedy, ile roślin/zwierząt objętych?",
        "timing": "Warunki i terminy: gleba/pasza, podlewanie, temperatura, pogoda lub zmiana paszy przed tym?",
        "done": "Co już robiono, jakim preparatem/paszą i kiedy? Jeśli nic, napisz: nic. Dokładnej dawki tu nie podam: etykieta albo weterynarz.",
    },
    "es": {
        "subject": "Caso nuevo. ¿Cultivo o animal? Variedad/raza si se conoce.",
        "stage": "¿Edad o fase de desarrollo? Para un animal: gestación/lactación si aplica.",
        "symptom": "Síntoma exacto: qué se ve, desde cuándo, cuántas plantas/animales afectados?",
        "timing": "Condiciones y plazos: suelo/pienso, riego, temperatura, clima o cambio de pienso antes?",
        "done": "¿Qué se hizo ya, con qué producto/pienso y cuándo? Si nada, escribe: nada. Aquí no se dará una dosis exacta: etiqueta o veterinario.",
    },
}

BUTTON_LABELS = {
    "ru": {"normal": "✅ Норма", "not_normal": "❌ Не норма",
           "cannot": "🤷 Не могу проверить", "human": "🧑 Нужен человек"},
    "en": {"normal": "✅ Normal", "not_normal": "❌ Not normal",
           "cannot": "🤷 Cannot check", "human": "🧑 Need a human"},
    "pl": {"normal": "✅ Norma", "not_normal": "❌ Nie norma",
           "cannot": "🤷 Nie mogę sprawdzić",
           "human": "🧑 Potrzebny człowiek"},
    "es": {"normal": "✅ Normal", "not_normal": "❌ No es normal",
           "cannot": "🤷 No puedo comprobarlo",
           "human": "🧑 Necesito una persona"},
}

_SUBJECT_WORDS = [
    "корова", "бык", "телёнок", "теленок", "коза", "овца", "свинья",
    "поросёнок", "поросенок", "кролик", "нутрия", "лошадь", "куры",
    "курица", "утки", "гуси", "индейки", "перепела", "цесарки",
    "пчёлы", "пчелы", "карп", "карась", "щука", "сом", "форель",
    "собака", "кошка", "картофель", "томат", "помидор", "огурец",
    "перец", "капуста", "морковь", "лук", "чеснок", "клубника",
    "земляника", "яблоня", "груша", "вишня", "слива", "смородина",
    "малина", "виноград", "пшеница", "рожь", "ячмень", "овёс", "овес",
    "кукуруза", "подсолнечник", "рапс", "свёкла", "свекла", "клевер",
    "люцерна", "cow", "goat", "pig", "hens", "chickens", "bees",
    "potatoes", "tomatoes", "cucumbers", "krowa", "koza", "świnia",
    "kury", "pszczoły", "ziemniaki", "pomidory", "ogórki", "vaca",
    "cabra", "cerdo", "gallinas", "abejas", "patatas", "tomates",
    "pepinos",
]


def parse_intake(text):
    """Разобрать шаблон приёма из одной строки, насколько возможно."""
    text = (text or "").strip()
    intake = {}
    if not text:
        return intake
    labeled = {
        "subject": r"(?:культура|животное|вид|subject|crop|animal|uprawa|zwierzę|cultivo)\s*[:=]\s*([^,;\n]+)",
        "stage": r"(?:возраст|фаза|стадия|age|stage|wiek|faza|edad|fase)\s*[:=]\s*([^,;\n]+)",
        "symptom": r"(?:симптом|жалоба|symptom|objaw|síntoma|sintoma)\s*[:=]\s*([^;\n]+)",
        "timing": r"(?:условия|сроки|когда|conditions|timing|warunki|terminy|condiciones|plazos)\s*[:=]\s*([^;\n]+)",
        "done": r"(?:уже делали|делали|препарат|корм|already done|product|robiono|preparat|ya se hizo|producto)\s*[:=]\s*([^;\n]+)",
    }
    for field, pattern in labeled.items():
        match = re.search(pattern, text, re.I)
        if match:
            intake[field] = match.group(1).strip()
    if "subject" not in intake:
        low = text.lower()
        for word in _SUBJECT_WORDS:
            if word in low:
                intake["subject"] = word
                break
    if "stage" not in intake:
        match = re.search(
            r"\b(\d+(?:[.,]\d+)?\s*(?:дней|дня|недель|недели|месяцев|"
            r"месяца|лет|года|days?|weeks?|months?|years?|dni|tygodni|"
            r"miesięcy|lat|días|dias|semanas|meses|años|anos))\b",
            text, re.I)
        if match:
            intake["stage"] = match.group(1)
    if "symptom" not in intake and len(text) >= 12 and (
            len(text) > 40 or re.search(
                r"желте|пятн|вздул|понос|диаре|мастит|фитофтор|не\s|"
                r"дохнут|кашл|хрома|symptom|disease|yellow|diarrhea|"
                r"objaw|choroba|żółkn|biegunka|síntoma|enfermedad|"
                r"amarill|diarrea",
                text, re.I)):
        intake["symptom"] = text[:500]
    if re.search(r"ничего не делали|ничего|nothing done|nic nie|"
                 r"nada se hizo", text, re.I):
        intake.setdefault("done", "ничего")
    return intake


def intake_missing(intake):
    """Следующее недостающее поле шаблона приёма или ''."""
    intake = intake or {}
    for field in INTAKE_SEQUENCE:
        if not intake.get(field):
            return field
    return ""


def step_buttons(case_id, request_id, language):
    labels = BUTTON_LABELS.get(language, BUTTON_LABELS["ru"])
    return {"inline_keyboard": [
        [{"text": labels["normal"],
          "callback_data": f"step:normal:{case_id}"},
         {"text": labels["not_normal"],
          "callback_data": f"step:not_normal:{case_id}"}],
        [{"text": labels["cannot"],
          "callback_data": f"step:cannot:{case_id}"},
         {"text": labels["human"],
          "callback_data": f"human:{case_id}"}],
        [{"text": f"{score}★",
          "callback_data": f"rate:{score}:{case_id}:{request_id or 0}"}
         for score in range(1, 6)],
    ]}


class BotApp:
    """Обработка одного update. sender(chat_id, text) — отправка ответа."""

    def __init__(self, config, store, engine, sender,
                 queue_workers=None, callback_answer=None):
        self.config = config
        self.store = store
        self.engine = engine
        self.sender = sender
        self.callback_answer = callback_answer
        self.admin_id = int(config.get("admin_chat_id") or 0)
        self.max_question = int(config.get("max_question_chars") or 2000)
        # Очередь: 0 = синхронно (тесты, CLI), >0 = воркеры в потоках.
        # run_polling передаёт queue_workers из конфига.
        if queue_workers is None:
            queue_workers = int(config.get("queue_workers") or 0) \
                if config.get("queue_enabled") else 0
        self.queue_workers = max(0, int(queue_workers or 0))
        self._queue = queue.Queue()
        self._queue_lock = threading.Lock()
        self._active_jobs = 0
        self._workers = []
        for index in range(self.queue_workers):
            worker = threading.Thread(
                target=self._worker_loop, daemon=True,
                name=f"selhoz-bot-worker-{index + 1}")
            worker.start()
            self._workers.append(worker)

    # -- очередь --------------------------------------------------------------
    def queue_status(self):
        with self._queue_lock:
            return {"workers": self.queue_workers,
                    "active": self._active_jobs,
                    "pending": self._queue.qsize()}

    def wait_idle(self, timeout=None):
        """Дождаться пустой очереди. Для тестов и аккуратной остановки."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            status = self.queue_status()
            if status["pending"] == 0 and status["active"] == 0:
                return True
            if deadline is not None and time.monotonic() > deadline:
                return False
            time.sleep(0.01)

    def shutdown_queue(self, timeout=5):
        self.wait_idle(timeout=timeout)
        for _ in self._workers:
            self._queue.put(None)

    def _worker_loop(self):
        while True:
            update = self._queue.get()
            try:
                if update is None:
                    return
                with self._queue_lock:
                    self._active_jobs += 1
                try:
                    self._handle_update_now(update)
                finally:
                    with self._queue_lock:
                        self._active_jobs -= 1
            finally:
                self._queue.task_done()

    @staticmethod
    def _is_queueable(update):
        callback = (update or {}).get("callback_query") or {}
        if callback:
            return str(callback.get("data") or "").startswith("step:")
        message = (update or {}).get("message") or {}
        text = (message.get("text") or "").strip()
        if not text:
            return False
        command = text.split()[0].split("@")[0].lower()
        # Команды учёта и помощи не ждут модель; вопрос и /ask ждут.
        return command == "/ask" or not command.startswith("/")

    def _send(self, chat_id, reply):
        if isinstance(reply, str):
            reply = Reply(reply)
        if not reply or not reply.text:
            return
        if reply.reply_markup:
            try:
                params = inspect.signature(self.sender).parameters
                accepts_markup = len(params) >= 3 or any(
                    p.kind == inspect.Parameter.VAR_POSITIONAL
                    for p in params.values())
            except (TypeError, ValueError):
                accepts_markup = True
            if accepts_markup:
                self.sender(chat_id, reply.text, reply.reply_markup)
                return
        self.sender(chat_id, reply.text)

    # -- вход ---------------------------------------------------------------
    def handle_update(self, update):
        if self.queue_workers and self._is_queueable(update):
            status = self.queue_status()
            ahead = status["active"] + status["pending"]
            position = max(1, ahead - self.queue_workers + 1)
            self._queue.put(update)
            threshold = int(self.config.get("queue_notice_threshold")
                            or 1)
            if ahead >= threshold:
                message = (update or {}).get("message") or {}
                callback = (update or {}).get("callback_query") or {}
                chat_id = ((message.get("chat") or {}).get("id")
                           or ((callback.get("message") or {})
                               .get("chat") or {}).get("id"))
                text = message.get("text") or ""
                language = detect_language(text)
                notice = {
                    "en": f"Request accepted. Queue position: {position}.",
                    "pl": f"Zapytanie przyjęte. Miejsce w kolejce: "
                          f"{position}.",
                    "es": f"Solicitud aceptada. Posición en la cola: "
                          f"{position}.",
                }.get(language,
                      f"Запрос принят. Место в очереди: {position}.")
                if chat_id is not None:
                    self._send(chat_id, Reply(notice))
            return position
        self._handle_update_now(update)
        return None

    def _handle_update_now(self, update):
        callback = (update or {}).get("callback_query") or {}
        if callback:
            self._handle_callback(callback)
            return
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
            reply = self.dispatch_reply(user_id, name, username, text)
        except Exception:  # бот не должен падать от одного сообщения
            log.exception("Ошибка обработки сообщения user=%s", user_id)
            reply = Reply("Внутренняя ошибка бота. Попробуй ещё раз "
                          "позже; если повторится, сообщи администратору.")
        self._send(chat_id, reply)

    def _handle_callback(self, callback):
        user = callback.get("from") or {}
        message = callback.get("message") or {}
        chat_id = (message.get("chat") or {}).get("id") or user.get("id")
        user_id = user.get("id")
        data = str(callback.get("data") or "")
        if chat_id is None or user_id is None or not data:
            return
        name = " ".join(x for x in (user.get("first_name"),
                                    user.get("last_name")) if x)
        self.store.touch_subscriber(
            user_id, name=name, username=user.get("username") or "")
        try:
            reply = self.dispatch_callback(user_id, data)
        except Exception:
            log.exception("Ошибка callback user=%s", user_id)
            reply = Reply("Внутренняя ошибка бота. Попробуй ещё раз "
                          "позже.")
        if self.callback_answer and callback.get("id"):
            try:
                self.callback_answer(callback["id"], "")
            except Exception:
                log.exception("answerCallbackQuery не прошёл")
        self._send(chat_id, reply)

    def dispatch(self, user_id, name, username, text):
        """Текстовый ответ для CLI и старых вызовов."""
        return self.dispatch_reply(user_id, name, username, text).text

    def dispatch_reply(self, user_id, name, username, text):
        command, _, arg = text.partition(" ")
        command = command.split("@")[0].lower()
        arg = arg.strip()
        is_admin = bool(self.admin_id) and user_id == self.admin_id

        if command in ("/start", "/help", "помощь"):
            return Reply(self._help(user_id, is_admin))
        if command in ("/language", "/lang", "/язык"):
            return Reply(self._set_language(user_id, arg))
        if command in ("/my", "/mystats", "/остаток"):
            return Reply(self._my(user_id))
        if command in ("/grant", "/revoke", "/extend", "/list",
                       "/users", "/stats", "/user", "/recent",
                       "/appeals", "/escalations", "/appeal",
                       "/closeappeal"):
            if command == "/stats" and not is_admin:
                return Reply(self._my(user_id))
            if not is_admin:
                return Reply("Эта команда только для администратора.")
            return Reply(self._admin(command, arg))
        if command in ("/new", "/newcase"):
            return self._new_case(user_id, arg)
        if command in ("/case", "/intake"):
            if arg:
                return self._new_case(user_id, arg)
            return Reply(self._case_text(user_id))
        if command in ("/close", "/closecase"):
            return Reply(self._close_case(user_id))
        if command in ("/history", "/steps"):
            return Reply(self._history_text(user_id))
        if command in ("/human", "/escalate"):
            return Reply(self._escalate(user_id, arg or "нужен человек"))
        if command == "/rate":
            return Reply(self._rate(user_id, arg))
        if command == "/ask":
            question = arg
        elif command.startswith("/"):
            return Reply("Не знаю такую команду. /help — помощь, вопрос "
                         "по хозяйству пиши обычным текстом, /new — "
                         "новый кейс.")
        else:
            question = text
        return self._ask(user_id, question)

    # -- тексты ---------------------------------------------------------------
    def _help(self, user_id, is_admin):
        state, sub = self.store.access_state(user_id)
        lines = [
            "selhoz-spravochnik: животные, растения, болезни и экстренные ситуации по шагам локальным ИИ.",
            f"Твой Telegram ID: {user_id}",
        ]
        if state == "active":
            lines.append(
                f"Доступ активен: тариф «{sub['plan']}», до "
                f"{_fmt_dt(sub['expires_at'])}.")
            lines.append(
                "Напиши обычным текстом: культура или животное, "
                "возраст/фаза, симптом, сроки и что уже делали. Ответ "
                "будет по шагам на языке твоего вопроса: что проверить, "
                "признак нормы, что исключает, следующий шаг. Точную "
                "дозу бот не называет: этикетка или ветеринар.")
            lines.append(
                "/new — новый кейс, бот спросит шаблон приёма по одному; "
                "можно одной строкой: /new картофель, цветение, "
                "пятна фитофторы на листьях с вчера, ничего не делали.")
            lines.append(
                "Дальше присылай результат проверки обычным текстом "
                "или кнопками «норма / не норма / не могу проверить» — "
                "бот продолжит тот же кейс.")
            lines.append("/case — текущий кейс, /history — шаги, "
                         "/close — закрыть кейс, /human — нужен человек, "
                         "/rate 1-5 — оценить ответ.")
            lines.append("/my — твой остаток и статистика. "
                         "/language ru|en|pl|es|auto — язык ответов; "
                         "материалы русские, бот переводит моделью.")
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
                "/appeals — открытые обращения к человеку; "
                "/appeal <id> — контекст; /closeappeal <id> [заметка] — "
                "закрыть обращение",
                "Тарифы: " + ", ".join(sorted(self.store.plans)),
            ]
        lines.append("")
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
        cases = self.store.case_stats(user_id)
        ratings = self.store.rating_stats(user_id)
        escalations = self.store.escalation_stats(user_id)
        lines.append(f"Кейсов: {cases['total']}, открытых: "
                     f"{cases['open']}, закрытых: {cases['closed']}")
        if ratings["total"]:
            lines.append(f"Твои оценки: {ratings['total']}, средняя "
                         f"{ratings['avg']}")
        if escalations["total"]:
            lines.append(f"Обращений к человеку: "
                         f"{escalations['total']}, открытых: "
                         f"{escalations['open']}")
        return "\n".join(lines)

    # -- кейсы, шаблон приёма, вопрос подписчика ------------------------------
    def _language(self, text, case=None, user_id=None):
        # Явный выбор пользователя (/language) сильнее автоопределения.
        if user_id is not None:
            pref = self.store.get_meta(f"language:{user_id}", "auto")
            if pref in ("ru", "en", "pl", "es"):
                return pref
        configured = str(self.config.get("default_language") or "auto")
        if configured in ("ru", "en", "pl", "es"):
            return configured
        if case and case.get("language") and len((text or "").split()) < 4:
            return case["language"]
        return detect_language(text)

    def _set_language(self, user_id, arg):
        names = {"ru": "русский", "en": "English", "pl": "polski",
                 "es": "español"}
        choice = (arg or "").strip().lower()
        aliases = {"русский": "ru", "russian": "ru", "english": "en",
                   "английский": "en", "polski": "pl", "польский": "pl",
                   "español": "es", "espanol": "es", "испанский": "es"}
        choice = aliases.get(choice, choice)
        if choice in names:
            self.store.set_meta(f"language:{user_id}", choice)
            return (f"Язык ответов: {names[choice]}. Материалы справочника "
                    "русские, бот переводит ответ моделью. "
                    "/language auto — снова по языку вопроса.")
        if choice == "auto":
            self.store.set_meta(f"language:{user_id}", "auto")
            return ("Язык ответов: авто, по языку вопроса "
                    "(RU/EN/PL/ES). Материалы справочника русские, "
                    "бот переводит ответ моделью.")
        current = self.store.get_meta(f"language:{user_id}", "auto")
        return ("Выбор языка ответов: /language ru — русский, "
                "/language en — English, /language pl — polski, "
                "/language es — español, /language auto — по языку "
                f"вопроса. Сейчас: {current}. Материалы справочника "
                "русские, бот переводит ответ моделью.")

    def _require_active(self, user_id):
        state, sub = self.store.access_state(user_id)
        if state != "active":
            self.store.log_request(user_id, "", [], "denied", error=state)
            return None, Reply(self._denied_text(user_id, state, sub))
        return sub, None

    def _new_case(self, user_id, arg):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied
        old = self.store.get_open_case(user_id)
        if old:
            self.store.close_case(old["id"])
        language = self._language(arg or "новый кейс", user_id=user_id)
        intake = parse_intake(arg) if arg else {}
        pending = intake_missing(intake) if arg else "subject"
        # Одна строка с симптомом: не мучаем вопросами, если уже есть
        # культура/животное и симптом — алгоритм важнее полного шаблона.
        ready_one_line = bool(arg and intake.get("subject")
                              and intake.get("symptom"))
        case = self.store.create_case(
            user_id, language=language, intake=intake,
            pending_field="" if ready_one_line else pending)
        self.store.add_case_step(case["id"], "system",
                                 "Кейс создан" + (f": {arg}" if arg else ""))
        if arg and ready_one_line:
            return self._diagnose(user_id, sub, case, arg)
        question = INTAKE_QUESTIONS[language][pending]
        if arg:
            question = (f"Кейс #{case['id']} создан, часть шаблона "
                        f"принята.\n" + question)
        return Reply(question)

    def _case_text(self, user_id):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied.text
        case = self.store.get_open_case(user_id)
        if not case:
            return "Открытого кейса нет. /new — начать новый кейс."
        intake = case["intake"]
        lines = [f"Кейс #{case['id']}, шаг {case['current_step']}, "
                 f"язык {case['language']}, создан "
                 f"{_fmt_dt(case['created_at'])}"]
        labels = {"subject": "Культура/животное",
                  "stage": "Возраст/фаза", "symptom": "Симптом",
                  "timing": "Условия/сроки", "done": "Уже делали"}
        for field, label in labels.items():
            if intake.get(field):
                lines.append(f"{label}: {intake[field]}")
        if case["pending_field"]:
            lines.append("Жду ответ на шаблон приёма: " +
                         INTAKE_QUESTIONS[case["language"]]
                         [case["pending_field"]])
        lines.append("/history — шаги, /close — закрыть, /new — новый.")
        return "\n".join(lines)

    def _close_case(self, user_id):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied.text
        case = self.store.get_open_case(user_id)
        if not case:
            return "Открытого кейса нет."
        self.store.add_case_step(case["id"], "system", "Кейс закрыт")
        self.store.close_case(case["id"])
        return f"Кейс #{case['id']} закрыт. /new — начать новый."

    def _history_text(self, user_id):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied.text
        case = self.store.get_open_case(user_id)
        if not case:
            return "Открытого кейса нет. /new — начать новый кейс."
        steps = self.store.case_history(case["id"], limit=30)
        if not steps:
            return f"Кейс #{case['id']}: шагов пока нет."
        lines = [f"История кейса #{case['id']}:"]
        for step in steps:
            text = (step["text"] or "").replace("\n", " ")[:220]
            result = f"/{step['result']}" if step["result"] else ""
            lines.append(f"{step['id']}. [{step['role']}{result}] {text}")
        return "\n".join(lines)

    def _fill_intake(self, user_id, sub, case, text):
        """Ответ на очередной вопрос шаблона приёма."""
        field = case["pending_field"]
        language = case["language"]
        intake = dict(case["intake"])
        value = text.strip()
        intake[field] = value
        # Из ответа заодно вытащить вид/возраст, если дали больше.
        # Симптом и «уже делали» из чужих полей не подмешивать.
        for key, parsed_value in parse_intake(value).items():
            if key in ("subject", "stage"):
                intake.setdefault(key, parsed_value)
        pending = intake_missing(intake)
        case = self.store.update_case(
            case["id"], intake=intake, pending_field=pending,
            language=language)
        self.store.add_case_step(case["id"], "user", text,
                                 result=f"intake:{field}")
        if pending:
            return Reply(INTAKE_QUESTIONS[language][pending])
        question = intake.get("symptom") or text
        return self._diagnose(user_id, sub, case, question,
                              already_logged=True)

    def _ask(self, user_id, question):
        question = (question or "").strip()
        sub, denied = self._require_active(user_id)
        if denied:
            return denied
        if len(question) > self.max_question:
            return Reply(f"Вопрос длиннее {self.max_question} символов. "
                         "Сократи до симптома, сроков и цифр.")
        case = self.store.get_open_case(user_id)
        if case and case["pending_field"]:
            # Ответы шаблона могут быть короткими: «ничего», «2 года».
            return self._fill_intake(user_id, sub, case, question)
        if len(question) < 5:
            return Reply("Опиши подробнее: культура или животное, "
                         "возраст/фаза, симптом, сроки, что уже делали. "
                         "Или /new — шаблон приёма по одному.")
        language = self._language(question, case, user_id=user_id)
        if not case:
            case = self.store.create_case(
                user_id, language=language,
                intake=parse_intake(question))
            self.store.add_case_step(case["id"], "system", "Кейс создан")
        else:
            merged = parse_intake(question)
            # Симптом существующего кейса не затираем результатом проверки.
            merged.pop("symptom", None)
            case = self.store.update_case(
                case["id"], intake=merged, language=language)
        return self._diagnose(user_id, sub, case, question)

    def _diagnose(self, user_id, sub, case, question,
                  already_logged=False, result_label=""):
        language = self._language(question, case, user_id=user_id)
        limit_reason = self.store.check_limit(sub)
        if limit_reason:
            self.store.log_request(user_id, question, [], "rate_limited",
                                   error=limit_reason, case_id=case["id"])
            return Reply(limit_reason)
        if not already_logged:
            self.store.add_case_step(case["id"], "user", question,
                                     result=result_label)
        history = self.store.case_history(case["id"], limit=30)
        context = {"language": language, "intake": case["intake"],
                   "history": history,
                   "current_step": case["current_step"] + 1}
        started = time.monotonic()
        try:
            result = self.engine.answer(question, context=context)
        except OllamaError as exc:
            latency = int((time.monotonic() - started) * 1000)
            request_id = self.store.log_request(
                user_id, question, [], "model_error", error=str(exc),
                latency_ms=latency, case_id=case["id"],
                model=getattr(self.engine.ollama, "model", ""))
            self.store.add_case_step(
                case["id"], "bot", "Локальная модель недоступна",
                result="model_error", request_id=request_id)
            log.warning("Ollama недоступна для user=%s: %s", user_id, exc)
            appeal = self._create_escalation(
                user_id, case, "model_error",
                f"Вопрос: {question}\nОшибка модели: {exc}")
            return Reply(
                "Локальная модель сейчас недоступна, ответ дать не "
                "могу. Попробуй позже; запрос записан в журнал, "
                "лимит за него потрачен как за попытку ответа."
                + (f"\nСоздано обращение к человеку #{appeal['id']}."
                   if appeal else ""))
        request_id = self.store.log_request(
            user_id, question, result["sources"], result["status"],
            latency_ms=result["latency_ms"], case_id=case["id"],
            answer_chars=len(result["text"]),
            prompt_tokens=result["prompt_tokens"],
            eval_tokens=result["eval_tokens"], model=result["model"])
        self.store.add_case_step(case["id"], "bot", result["text"],
                                 result=result["status"],
                                 request_id=request_id)
        case = self.store.update_case(
            case["id"], current_step=case["current_step"] + 1,
            language=result.get("language") or language)
        text = result["text"]
        if result.get("uncertain") or result["status"] == "need_info":
            appeal = self._create_escalation(
                user_id, case, "bot_uncertain",
                self._case_context_text(case, question))
            if appeal:
                text += (f"\n\nБот не уверен в ответе, создано обращение "
                         f"к человеку #{appeal['id']}. Кнопка «нужен "
                         f"человек» тоже работает.")
        markup = step_buttons(case["id"], request_id,
                              result.get("language") or language) \
            if result["status"] in ("ok", "need_info") else None
        return Reply(text, markup)

    def _case_context_text(self, case, last_text=""):
        intake = case.get("intake") or {}
        lines = [f"Кейс #{case['id']}, подписчик {case['chat_id']}, "
                 f"шаг {case['current_step']}"]
        for key, value in intake.items():
            if value:
                lines.append(f"{key}: {value}")
        history = self.store.case_history(case["id"], limit=12)
        for step in history:
            lines.append(f"[{step['role']}"
                         + (f"/{step['result']}" if step["result"]
                            else "") + "] " +
                         (step["text"] or "").replace("\n", " ")[:400])
        if last_text:
            lines.append("Последнее сообщение: " + last_text[:1000])
        return "\n".join(lines)

    def _create_escalation(self, user_id, case, reason, context):
        # Не плодить дубли открытых обращений по одному кейсу и причине.
        for appeal in self.store.list_escalations(status="open",
                                                  limit=50):
            if appeal["chat_id"] == user_id and \
                    appeal["case_id"] == (case["id"] if case else None) \
                    and appeal["reason"] == reason:
                return appeal
        appeal = self.store.create_escalation(
            user_id, reason, case_id=case["id"] if case else None,
            context=context)
        if case:
            self.store.add_case_step(case["id"], "system",
                                     f"Эскалация #{appeal['id']}: {reason}",
                                     result="escalation")
        if self.config.get("escalation_notify_admin", True) and \
                self.admin_id and self.admin_id != user_id:
            try:
                self._send(self.admin_id, Reply(
                    f"Обращение к человеку #{appeal['id']}\n"
                    f"Подписчик: {user_id}\nПричина: {reason}\n"
                    f"{context[:2500]}\n"
                    f"/appeal {appeal['id']} — контекст, "
                    f"/closeappeal {appeal['id']} — закрыть."))
            except Exception:
                log.exception("Не удалось уведомить админа об эскалации")
        return appeal

    def _escalate(self, user_id, reason):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied.text
        case = self.store.get_open_case(user_id)
        context = self._case_context_text(case, reason) if case else reason
        appeal = self._create_escalation(user_id, case, "human_request",
                                         context)
        return (f"Обращение к человеку #{appeal['id']} создано. "
                "Администратор увидит контекст кейса; бот пока может "
                "продолжать шаги, если пришлёшь результат проверки.")

    def _rate(self, user_id, arg):
        sub, denied = self._require_active(user_id)
        if denied:
            return denied.text
        try:
            score = int(arg.split()[0])
        except (ValueError, IndexError):
            return "Формат: /rate 1-5"
        case = self.store.get_open_case(user_id)
        try:
            self.store.add_rating(user_id, score,
                                  case_id=case["id"] if case else None)
        except ValueError as exc:
            return str(exc)
        return f"Спасибо, оценка {score}/5 записана."

    def dispatch_callback(self, user_id, data):
        parts = str(data or "").split(":")
        sub, denied = self._require_active(user_id)
        if denied:
            return denied
        if len(parts) >= 3 and parts[0] == "rate":
            score, case_id = int(parts[1]), int(parts[2])
            request_id = int(parts[3]) if len(parts) > 3 else None
            case = self.store.get_case(case_id)
            if not case or case["chat_id"] != user_id:
                return Reply("Этот кейс не твой или уже удалён.")
            self.store.add_rating(user_id, score, case_id=case_id,
                                  request_id=request_id or None)
            self.store.add_case_step(case_id, "user", f"Оценка {score}/5",
                                     result="rating",
                                     request_id=request_id or None)
            return Reply(f"Спасибо, оценка {score}/5 записана.")
        if len(parts) >= 2 and parts[0] == "human":
            case = self.store.get_case(int(parts[1]))
            if not case or case["chat_id"] != user_id:
                return Reply("Этот кейс не твой или уже удалён.")
            appeal = self._create_escalation(
                user_id, case, "human_request",
                self._case_context_text(case, "кнопка «нужен человек»"))
            return Reply(f"Обращение к человеку #{appeal['id']} создано. "
                         "Администратор увидит контекст кейса.")
        if len(parts) >= 3 and parts[0] == "step":
            result_label, case_id = parts[1], int(parts[2])
            case = self.store.get_case(case_id)
            if not case or case["chat_id"] != user_id:
                return Reply("Этот кейс не твой или уже удалён.")
            if case["status"] != "open":
                return Reply("Кейс закрыт. /new — начать новый.")
            language = case["language"]
            phrases = {
                "ru": {"normal": "Результат текущего шага: норма. "
                                  "Дай следующий шаг по этому кейсу.",
                       "not_normal": "Результат текущего шага: не норма. "
                                     "Дай следующий шаг по этому кейсу.",
                       "cannot": "Текущий шаг проверить не могу. Дай "
                                 "альтернативную проверку или следующий "
                                 "шаг без этой проверки."},
                "en": {"normal": "Current step result: normal. Give the "
                                 "next step for this case.",
                       "not_normal": "Current step result: not normal. "
                                     "Give the next step for this case.",
                       "cannot": "I cannot check the current step. "
                                 "Give an alternative check or the next "
                                 "step without this check."},
                "pl": {"normal": "Wynik bieżącego kroku: norma. Daj "
                                 "następny krok w tej sprawie.",
                       "not_normal": "Wynik bieżącego kroku: nie norma. "
                                     "Daj następny krok w tej sprawie.",
                       "cannot": "Nie mogę sprawdzić bieżącego kroku. Daj "
                                 "alternatywne sprawdzenie albo następny "
                                 "krok bez tej kontroli."},
                "es": {"normal": "Resultado del paso actual: normal. "
                                 "Da el siguiente paso de este caso.",
                       "not_normal": "Resultado del paso actual: no es "
                                     "normal. Da el siguiente paso de "
                                     "este caso.",
                       "cannot": "No puedo comprobar el paso actual. Da una "
                                 "comprobación alternativa o el "
                                 "siguiente paso sin esta comprobación."},
            }
            question = phrases.get(language, phrases["ru"]).get(
                result_label)
            if not question:
                return Reply("Не знаю такую кнопку.")
            return self._diagnose(user_id, sub, case, question,
                                  result_label=result_label)
        return Reply("Не знаю такую кнопку.")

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
            if command in ("/appeals", "/escalations"):
                return self._appeals()
            if command == "/appeal":
                return self._appeal_card(int(parts[0]))
            if command == "/closeappeal":
                appeal_id = int(parts[0])
                note = " ".join(parts[1:])
                if self.store.close_escalation(appeal_id, note):
                    return f"Обращение #{appeal_id} закрыто."
                return (f"Открытого обращения #{appeal_id} нет "
                        "(уже закрыто или не существовало).")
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
            f"Кейсы: {self.store.case_stats(chat_id)['total']}, "
            f"оценок: {self.store.rating_stats(chat_id)['total']} "
            f"(средняя {self.store.rating_stats(chat_id)['avg'] or '—'}), "
            f"эскалаций открытых: "
            f"{self.store.escalation_stats(chat_id)['open']}",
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
            "Статистика selhoz-бота",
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
        if stats["top_sources"]:
            lines.append("Топ разделов/тем:")
            for name, count in stats["top_sources"]:
                lines.append(f"  {count} — {name}")
        cases = stats.get("cases") or {}
        ratings = stats.get("ratings") or {}
        escalations = stats.get("escalations") or {}
        lines.append(f"Кейсы: {cases.get('total', 0)}, открытых "
                     f"{cases.get('open', 0)}, закрытых "
                     f"{cases.get('closed', 0)}")
        lines.append(f"Оценки ответов: {ratings.get('total', 0)}, "
                     f"средняя {ratings.get('avg') or '—'}, хороших "
                     f"(4-5) {ratings.get('good', 0)}, плохих (1-2) "
                     f"{ratings.get('bad', 0)}")
        lines.append(f"Эскалации к человеку: "
                     f"{escalations.get('total', 0)}, открытых "
                     f"{escalations.get('open', 0)}, закрытых "
                     f"{escalations.get('closed', 0)}")
        queue = self.queue_status()
        lines.append(f"Очередь: воркеров {queue['workers']}, активно "
                     f"{queue['active']}, ждёт {queue['pending']}")
        return "\n".join(lines)

    def _appeals(self):
        appeals = self.store.list_escalations(status="open", limit=20)
        if not appeals:
            return "Открытых обращений к человеку нет."
        lines = [f"Открытые обращения ({len(appeals)}):"]
        for appeal in appeals:
            lines.append(
                f"#{appeal['id']} | {_fmt_dt(appeal['ts'])} | "
                f"подписчик {appeal['chat_id']} | кейс "
                f"{appeal['case_id'] or '—'} | {appeal['reason']}")
        lines.append("/appeal <id> — контекст, /closeappeal <id> — "
                     "закрыть.")
        return "\n".join(lines)

    def _appeal_card(self, appeal_id):
        appeal = self.store.get_escalation(appeal_id)
        if not appeal:
            return f"Обращения #{appeal_id} нет."
        return "\n".join([
            f"Обращение #{appeal['id']}: {appeal['status']}, "
            f"{_fmt_dt(appeal['ts'])}",
            f"Подписчик: {appeal['chat_id']}, кейс: "
            f"{appeal['case_id'] or '—'}, причина: {appeal['reason']}",
            "Контекст:",
            appeal["context"] or "—",
            f"Заметка админа: {appeal['admin_note'] or '—'}",
        ])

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
    app = BotApp(
        config, store, engine, sender=client.send_message,
        queue_workers=int(config.get("queue_workers") or 2),
        callback_answer=getattr(client, "answer_callback_query", None))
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
                app.wait_idle(timeout=30)
                app.shutdown_queue(timeout=1)
                return handled
