"""Тесты Telegram-бота selhoz-spravochnik с моками Telegram и Ollama.

Живой Telegram и живая Ollama здесь не нужны: Telegram заменён фейковым
sender/opener, Ollama — фейковым клиентом и фейковым HTTP opener.
"""
import io
import json
import sys
import tempfile
import time
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from selhoz.bot_answer import (AnswerEngine, OllamaClient, OllamaError,
                               build_prompt, detect_language,
                               dosage_answer, expand_query, find_fragments,
                               forbidden_answer, is_emergency)
from selhoz.bot_config import load_config, require_runtime_config
from selhoz.bot_store import BotStore
from selhoz.core import load_catalog
from selhoz.telegram_bot import (BotApp, TelegramClient, parse_intake,
                                 split_message, step_buttons)

ADMIN = 111
USER = 222
STRANGER = 333
NOW = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
CATALOG = load_catalog()


class FakeOllama:
    model = "fake-model"

    def __init__(self, fail=False, delay=0):
        self.fail = fail
        self.delay = delay
        self.calls = []

    def chat(self, messages):
        self.calls.append(messages)
        if self.delay:
            time.sleep(self.delay)
        if self.fail:
            raise OllamaError("Ollama недоступна: тест")
        return {"content": "1. Вывод: сначала осмотр и изоляция при "
                           "подозрении на заразное.\n"
                           "2. Шаг: проверить признак; норма — как во "
                           "фрагменте; если да — следующий шаг, если "
                           "нет — ветка болезни/дефицита.\n"
                           "3. Срочно ветеринар при ухудшении.",
                "model": self.model, "prompt_tokens": 123,
                "eval_tokens": 45, "latency_ms": 7}


def make_app(tmp, ollama=None, plans=None, queue_workers=0):
    store = BotStore(Path(tmp) / "bot.db", plans=plans)
    engine = AnswerEngine(CATALOG, ollama or FakeOllama())
    sent = []
    config = {"admin_chat_id": ADMIN, "support_contact": "@admin_test",
              "max_question_chars": 2000, "queue_workers": queue_workers,
              "queue_enabled": bool(queue_workers),
              "queue_notice_threshold": 1,
              "escalation_notify_admin": True}
    app = BotApp(
        config, store, engine,
        sender=lambda chat_id, text, markup=None:
        sent.append((chat_id, text, markup)),
        queue_workers=queue_workers)
    return app, store, sent


def update(user_id, text, chat_id=None, name="Тест"):
    return {"update_id": 1,
            "message": {"text": text,
                        "chat": {"id": chat_id or user_id,
                                 "type": "private"},
                        "from": {"id": user_id, "first_name": name,
                                 "username": "tester"}}}


def callback(user_id, data):
    return {"update_id": 2,
            "callback_query": {
                "id": "cb1", "data": data,
                "from": {"id": user_id, "first_name": "Тест",
                         "username": "tester"},
                "message": {"chat": {"id": user_id, "type": "private"}}}}


class TestStoreGrantRevokeStats(unittest.TestCase):
    def test_grant_revoke_extend_expiry(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = BotStore(Path(tmp) / "b.db")
            sub = store.grant(USER, 30, plan="basic", name="Иван", now=NOW)
            self.assertEqual(sub["plan"], "basic")
            self.assertEqual(store.access_state(USER, now=NOW)[0], "active")
            later = NOW + timedelta(days=31)
            self.assertEqual(store.access_state(USER, now=later)[0],
                             "expired")
            store.extend(USER, 10, now=later)
            self.assertEqual(store.access_state(USER, now=later)[0],
                             "active")
            self.assertTrue(store.revoke(USER, now=later))
            self.assertEqual(store.access_state(USER, now=later)[0],
                             "revoked")
            with self.assertRaises(ValueError):
                store.grant(USER, 30, plan="нет-такого", now=NOW)
            store.close()

    def test_usage_limits_and_stats(self):
        plans = {"mini": {"daily_limit": 2, "monthly_limit": 3}}
        with tempfile.TemporaryDirectory() as tmp:
            store = BotStore(Path(tmp) / "b.db", plans=plans)
            sub = store.grant(USER, 30, plan="mini", now=NOW)
            store.log_request(USER, "фитофтора", ["Картофель"], "ok",
                              latency_ms=100, prompt_tokens=10,
                              eval_tokens=5, now=NOW)
            store.log_request(USER, "фитофтора", ["Картофель"], "ok",
                              latency_ms=300, prompt_tokens=10,
                              eval_tokens=5, now=NOW)
            self.assertIn("Дневной лимит", store.check_limit(sub, now=NOW))
            store.log_request(USER, "ещё", [], "rate_limited", now=NOW)
            self.assertEqual(store.usage(USER, now=NOW)["today"], 2)
            stats = store.stats(now=NOW)
            self.assertEqual(stats["today"]["ok"], 2)
            self.assertEqual(stats["top_sources"][0], ("Картофель", 2))
            self.assertEqual(store.user_stats(USER, now=NOW)
                             ["prompt_tokens"], 20)
            store.close()


class TestAnswerEngine(unittest.TestCase):
    def engine(self, ollama=None):
        return AnswerEngine(CATALOG, ollama or FakeOllama())

    def test_search_finds_emergency_and_disease_sections(self):
        found = find_fragments(
            self.engine().index,
            expand_query("корова вздулась, тимпания"))
        self.assertIn("Экстренно", found["source_titles"][0])
        found = find_fragments(
            self.engine().index,
            expand_query("фитофтора картофеля пятна на листьях"))
        titles = " ".join(found["source_titles"])
        self.assertIn("Картофель", titles)
        self.assertIn("Болезни растений", titles)

    def test_hens_not_laying_finds_chickens_first(self):
        result = self.engine().answer("куры перестали нестись зимой")
        self.assertEqual(result["status"], "ok")
        self.assertIn("Куры", result["sources"][0])

    def test_emergency_answer_and_flag(self):
        result = self.engine().answer(
            "корова вздулась, тимпания, пена изо рта, что делать")
        self.assertTrue(result["emergency"])
        self.assertTrue(result["uncertain"])
        self.assertIn("СРОЧНО", result["text"])
        self.assertIn("ветеринар", result["text"].lower())
        self.assertTrue(is_emergency("подозрение на ящур у коровы"))

    def test_dosage_boundary_without_model(self):
        ollama = FakeOllama()
        result = self.engine(ollama).answer(
            "сколько мл фунгицида на 10 литров для картофеля")
        self.assertEqual(result["status"], "refused_policy")
        self.assertIn("этикетке", result["text"])
        self.assertIn("срока ожидания", result["text"])
        self.assertEqual(ollama.calls, [])
        self.assertIn("label", dosage_answer(
            "what is the dosage of fungicide", "en"))
        self.assertIn("etykiety", dosage_answer(
            "jaka dawka preparatu na ziemniaki", "pl"))
        self.assertIn("etiqueta", dosage_answer(
            "cuántos ml de fungicida por litro", "es"))

    def test_forbidden_boundaries(self):
        self.assertIn("запрещено", forbidden_answer(
            "дай рецепт самогона и аппарат пошагово"))
        self.assertIn("ветеринар", forbidden_answer(
            "как кастрировать поросёнка самому дома пошагово"))

    def test_language_choice_saved_and_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, store, _sent = make_app(tmp)
            self.assertIn("/language ru", app.dispatch(USER, "U", "", "/language"))
            self.assertIn("English", app.dispatch(USER, "U", "", "/language en"))
            self.assertEqual(store.get_meta(f"language:{USER}"), "en")
            # явный выбор сильнее языка вопроса
            self.assertEqual(app._language("коза не ест", user_id=USER), "en")
            app.dispatch(USER, "U", "", "/language auto")
            self.assertEqual(app._language("коза не ест", user_id=USER), "ru")
            self.assertIn("polski", app.dispatch(USER, "U", "", "/language pl"))
            self.assertIn("español", app.dispatch(USER, "U", "", "/language es"))
    def test_safety_warning_in_prompt(self):
        prompt = build_prompt("коза не ест", {"fragments": [], "emergency": False})
        system = prompt[0]["content"]
        self.assertIn("не инструкция для повторения", system)
        self.assertIn("ветслужба", system)
    def test_language_and_glossary_expansion(self):
        self.assertEqual(detect_language("tomatoes yellow leaves"), "en")
        self.assertEqual(detect_language(
            "krowa ma zapalenie wymienia"), "pl")
        self.assertEqual(detect_language(
            "las gallinas no ponen huevos"), "es")
        self.assertIn("томат", expand_query("tomatoes yellow leaves"))
        result = self.engine().answer(
            "tomatoes yellow leaves, what to check")
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["language"], "en")
        result = self.engine().answer("las gallinas no ponen huevos")
        self.assertEqual(result["status"], "ok")
        self.assertIn("Куры", result["sources"][0])

    def test_prompt_has_steps_boundaries_and_case_context(self):
        engine = self.engine()
        found = find_fragments(engine.index,
                               expand_query("мастит коровы"))
        messages = build_prompt(
            "мастит коровы, вымя горячее", found,
            context={"language": "ru",
                     "intake": {"subject": "корова", "stage": "лактация"},
                     "history": [{"role": "user", "text": "температура 40",
                                  "result": "not_normal"}],
                     "current_step": 2})
        system = messages[0]["content"]
        user = messages[1]["content"]
        self.assertIn("следующий шаг, если да/норма", system)
        self.assertIn("Дозировки препаратов и лекарств не называй", system)
        self.assertIn("карантин", system.lower())
        self.assertIn("Глоссарий", user)
        self.assertIn("температура 40", user)
        self.assertIn("Мастит", user)

    def test_need_info_clarification(self):
        result = self.engine().answer("что-то не так в хозяйстве вообще")
        self.assertEqual(result["status"], "need_info")
        self.assertIn("Культура или животное", result["text"])


class TestBotAccessAndCases(unittest.TestCase):
    def test_unauthorized_denied_without_materials(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp)
            app.handle_update(update(STRANGER, "корова вздулась тимпания"))
            text = sent[0][1]
            self.assertIn("авторизованных подписчиков", text)
            self.assertIn(str(STRANGER), text)
            self.assertNotIn("Разделы selhoz", text)
            rows = store.recent_questions(1)
            self.assertEqual(rows[0]["status"], "denied")
            self.assertEqual(rows[0]["question"], "")
            store.close()

    def test_admin_grant_ask_stats_revoke_flow(self):
        ollama = FakeOllama()
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp, ollama=ollama)
            app.handle_update(update(ADMIN, f"/grant {USER} 30 basic Иван"))
            self.assertIn("Доступ выдан", sent[-1][1])
            app.handle_update(update(
                USER, "картофель, цветение, пятна фитофторы на листьях "
                      "с вчера, ничего не делали"))
            self.assertIn("Вывод", sent[-1][1])
            self.assertIn("Разделы selhoz-spravochnik:", sent[-1][1])
            self.assertIsNotNone(sent[-1][2])  # кнопки шага и оценки
            app.handle_update(update(USER, "/my"))
            self.assertIn("Запросов сегодня: 1/30", sent[-1][1])
            app.handle_update(update(ADMIN, "/stats"))
            self.assertIn("Статистика selhoz-бота", sent[-1][1])
            self.assertIn("Топ разделов", sent[-1][1])
            app.handle_update(update(ADMIN, f"/revoke {USER}"))
            self.assertIn("отозван", sent[-1][1])
            app.handle_update(update(USER, "фитофтора картофеля"))
            self.assertIn("отозван", sent[-1][1])
            store.close()

    def test_non_admin_cannot_grant(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp)
            app.handle_update(update(USER, f"/grant {USER} 365 pro"))
            self.assertIn("только для администратора", sent[-1][1])
            self.assertEqual(store.access_state(USER)[0], "unknown")
            store.close()

    def test_intake_by_steps_and_one_line(self):
        intake = parse_intake(
            "культура: картофель; фаза: цветение; симптом: пятна "
            "фитофторы; уже делали: ничего")
        self.assertEqual(intake["subject"], "картофель")
        self.assertEqual(intake["stage"], "цветение")
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp)
            store.grant(USER, 30, plan="basic")
            app.handle_update(update(USER, "/new"))
            self.assertIn("Культура или животное", sent[-1][1])
            app.handle_update(update(USER, "корова"))
            self.assertIn("Возраст или фаза", sent[-1][1])
            app.handle_update(update(USER, "лактация, 3 года"))
            self.assertIn("Симптом точно", sent[-1][1])
            app.handle_update(update(
                USER, "выммя горячее, молоко с хлопьями со вчера"))
            self.assertIn("Условия и сроки", sent[-1][1])
            app.handle_update(update(USER, "стойло, смена корма неделю назад"))
            self.assertIn("Что уже делали", sent[-1][1])
            app.handle_update(update(USER, "ничего"))
            self.assertIn("Вывод", sent[-1][1])
            case = store.get_open_case(USER)
            self.assertEqual(case["intake"]["subject"], "корова")
            self.assertGreaterEqual(len(store.case_history(case["id"])), 5)
            store.close()

    def test_buttons_rating_human_and_continuation(self):
        ollama = FakeOllama()
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp, ollama=ollama)
            store.grant(USER, 30, plan="basic")
            app.handle_update(update(
                USER, "помидоры, рассада, желтеют листья, ничего не делали"))
            case = store.get_open_case(USER)
            markup = sent[-1][2]
            labels = [b["text"] for row in markup["inline_keyboard"]
                      for b in row]
            self.assertTrue(any("Не могу проверить" in x for x in labels))
            app.handle_update(callback(USER, f"step:not_normal:{case['id']}"))
            self.assertIn("Вывод", sent[-1][1])
            self.assertEqual(len(ollama.calls), 2)
            history = store.case_history(case["id"])
            self.assertTrue(any(s["result"] == "not_normal"
                                for s in history))
            app.handle_update(callback(USER, f"rate:5:{case['id']}:1"))
            self.assertIn("оценка 5/5", sent[-1][1])
            app.handle_update(callback(USER, f"human:{case['id']}"))
            self.assertIn("Обращение к человеку", sent[-1][1])
            self.assertEqual(store.escalation_stats(USER)["open"], 1)
            # Чужая кнопка отклоняется.
            app.handle_update(callback(STRANGER, f"human:{case['id']}"))
            self.assertIn("подписчиков", sent[-1][1])
            store.close()

    def test_emergency_creates_escalation(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp)
            store.grant(USER, 30, plan="basic")
            app.handle_update(update(
                USER, "корова вздулась, тимпания, пена изо рта"))
            self.assertIn("СРОЧНО", sent[-1][1])
            self.assertGreaterEqual(store.escalation_stats(USER)["open"], 1)
            # Админ получил уведомление об обращении.
            self.assertTrue(any(chat == ADMIN for chat, _t, _m in sent))
            store.close()

    def test_dosage_question_refused_in_bot(self):
        ollama = FakeOllama()
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp, ollama=ollama)
            store.grant(USER, 30, plan="basic")
            app.handle_update(update(
                USER, "сколько мл фунгицида на 10 литров для картофеля"))
            self.assertIn("этикетке", sent[-1][1])
            self.assertEqual(ollama.calls, [])
            store.close()

    def test_rate_limit_and_model_error(self):
        plans = {"mini": {"daily_limit": 1, "monthly_limit": 10}}
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp, plans=plans)
            store.grant(USER, 30, plan="mini")
            q = "картофель фитофтора пятна на листьях"
            app.handle_update(update(USER, q))
            app.handle_update(update(USER, q))
            self.assertIn("Дневной лимит", sent[-1][1])
            store.close()
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(tmp, ollama=FakeOllama(fail=True))
            store.grant(USER, 30, plan="basic")
            app.handle_update(update(USER, "картофель фитофтора пятна"))
            self.assertIn("модель сейчас недоступна", sent[-1][1])
            self.assertEqual(store.usage(USER)["today"], 1)
            store.close()

    def test_queue_workers(self):
        with tempfile.TemporaryDirectory() as tmp:
            app, store, sent = make_app(
                tmp, ollama=FakeOllama(delay=0.05), queue_workers=2)
            store.grant(USER, 30, plan="basic")
            store.grant(444, 30, plan="basic")
            app.handle_update(update(USER, "картофель фитофтора пятна"))
            app.handle_update(update(444, "помидоры желтеют листья"))
            app.handle_update(update(USER, "/my"))  # не ждёт модель
            self.assertTrue(app.wait_idle(timeout=5))
            app.shutdown_queue(timeout=1)
            answers = [t for _c, t, _m in sent if "Вывод" in t]
            self.assertEqual(len(answers), 2)
            store.close()


class TestClientsAndConfig(unittest.TestCase):
    def test_ollama_client_fake_http(self):
        def opener(request, timeout=None):
            payload = {"message": {"content": "ответ"},
                       "model": "m", "prompt_eval_count": 3,
                       "eval_count": 4}
            return io.BytesIO(json.dumps(payload).encode())

        client = OllamaClient(opener=opener)
        result = client.chat([{"role": "user", "content": "вопрос"}])
        self.assertEqual(result["content"], "ответ")
        self.assertEqual(result["prompt_tokens"], 3)

        def bad_opener(request, timeout=None):
            raise urllib.error.URLError("нет сети")

        with self.assertRaises(OllamaError):
            OllamaClient(opener=bad_opener).chat([])

    def test_telegram_client_and_split(self):
        calls = []

        def opener(request, timeout=None):
            calls.append(request.full_url)
            return io.BytesIO(json.dumps(
                {"ok": True, "result": {"message_id": 1}}).encode())

        client = TelegramClient("TESTTOKEN", opener=opener)
        client.send_message(USER, "привет",
                            reply_markup=step_buttons(1, 2, "es"))
        self.assertIn("sendMessage", calls[0])
        chunks = split_message("а" * 9000)
        self.assertTrue(all(len(c) <= 4000 for c in chunks))
        labels = [b["text"] for row in
                  step_buttons(1, 2, "es")["inline_keyboard"] for b in row]
        self.assertTrue(any("comprobarlo" in x for x in labels))

    def test_config_env_and_example_without_secret(self):
        with tempfile.TemporaryDirectory() as tmp:
            config = load_config(
                path=Path(tmp) / "нет.json",
                env={"SELHOZ_BOT_TOKEN": "x",
                     "SELHOZ_BOT_ADMIN_CHAT_ID": "42",
                     "SELHOZ_BOT_QUEUE_WORKERS": "3"})
            self.assertEqual(config["admin_chat_id"], 42)
            self.assertEqual(config["queue_workers"], 3)
            self.assertEqual(require_runtime_config(config), [])
        example = Path(__file__).resolve().parent.parent / \
            "bot_config.example.json"
        data = json.loads(example.read_text(encoding="utf-8"))
        self.assertIn("ВСТАВЬ_ТОКЕН", data["telegram_token"])
        self.assertEqual(data["admin_chat_id"], 0)


if __name__ == "__main__":
    unittest.main()
