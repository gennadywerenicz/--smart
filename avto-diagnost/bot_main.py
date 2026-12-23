#!/usr/bin/env python3
"""Telegram-бот avto-diagnost: локальный ИИ для авторизованных подписчиков.

Запуск бота:      python3 bot_main.py run
Проверка Ollama:  python3 bot_main.py check
Учёт из консоли:  python3 bot_main.py grant <id> <дней> <тариф> [имя]
                  python3 bot_main.py revoke <id>
                  python3 bot_main.py extend <id> <дней>
                  python3 bot_main.py list
                  python3 bot_main.py stats [id]

Токен и admin chat_id: env AVTO_BOT_TOKEN / AVTO_BOT_ADMIN_CHAT_ID или
config_local.json рядом с программой (пример: bot_config.example.json).
Подробно: docs/TELEGRAM-BOT.md.
"""
import logging
import sys

from avto.bot_answer import AnswerEngine, OllamaClient, OllamaError
from avto.bot_config import load_config, require_runtime_config
from avto.bot_store import BotStore
from avto.core import list_methods, load_catalog
from avto.telegram_bot import BotApp, run_polling


def build(config):
    store = BotStore(config["db_path"], plans=config["plans"],
                     tz_name=config["timezone"])
    ollama = OllamaClient(base_url=config["ollama_url"],
                          model=config["ollama_model"],
                          timeout=config["ollama_timeout"],
                          num_ctx=config["ollama_num_ctx"],
                          temperature=config["ollama_temperature"])
    methods = list_methods(load_catalog())
    engine = AnswerEngine(methods, ollama,
                          max_methods=config["max_methods"],
                          context_chars=config["context_chars"])
    return store, ollama, engine


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    command = (argv[0].lower() if argv else "run")
    args = argv[1:]
    config = load_config()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    store, ollama, engine = build(config)
    try:
        if command == "run":
            errors = require_runtime_config(config)
            if errors:
                for error in errors:
                    print(f"Ошибка конфига: {error}", file=sys.stderr)
                print("Пример конфига: bot_config.example.json, "
                      "инструкция: docs/TELEGRAM-BOT.md",
                      file=sys.stderr)
                return 2
            try:
                run_polling(config, store, engine)
            except KeyboardInterrupt:
                print("\nБот остановлен. Учёт и журнал сохранены в SQLite.")
            return 0
        if command == "check":
            try:
                result = ollama.check()
            except OllamaError as exc:
                print(f"Ollama: {exc}")
                return 1
            print(f"Ollama доступна: {config['ollama_url']}")
            print("Модели: " + (", ".join(result["models"]) or "нет"))
            print(f"Модель бота {config['ollama_model']}: "
                  + ("есть" if result["model_present"] else
                     "НЕ найдена, скачай: ollama pull "
                     + config["ollama_model"]))
            print(f"База учёта: {config['db_path']}")
            errors = require_runtime_config(config)
            print("Токен/admin: " + ("настроены" if not errors
                                     else "; ".join(errors)))
            return 0 if result["model_present"] else 1
        # Команды учёта из консоли используют тот же обработчик, что и
        # админ в Telegram: один код, одна логика grant/revoke/stats.
        admin_id = config["admin_chat_id"] or 1
        replies = []
        app = BotApp({**config, "admin_chat_id": admin_id}, store, engine,
                     sender=lambda chat_id, text: replies.append(text))
        mapping = {"grant": "/grant", "revoke": "/revoke",
                   "extend": "/extend", "list": "/list",
                   "stats": "/stats", "user": "/user",
                   "recent": "/recent", "appeals": "/appeals",
                   "appeal": "/appeal", "closeappeal": "/closeappeal"}
        if command in mapping:
            reply = app.dispatch(
                admin_id, "admin", "",
                mapping[command] + (" " + " ".join(args) if args else ""))
            print(reply)
            return 0
        print(__doc__)
        return 2
    finally:
        store.close()


if __name__ == "__main__":
    raise SystemExit(main())
