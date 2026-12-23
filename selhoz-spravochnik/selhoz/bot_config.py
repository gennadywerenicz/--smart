"""Конфиг Telegram-бота selhoz-spravochnik.

Секреты (токен бота, admin chat_id) берутся из переменных окружения
или из config_local.json рядом с программой. config_local.json в git
не кладут (см. .gitignore), в репозитории лежит только пример без
секретов: bot_config.example.json.
"""
import json
import os
from pathlib import Path

from selhoz.bot_store import DEFAULT_PLANS
from selhoz.core import ROOT
from pathlib import Path as _Path
ROOT = _Path(ROOT)

DEFAULTS = {
    "telegram_token": "",
    "admin_chat_id": 0,
    "support_contact": "",          # куда писать за доступом, напр. @username
    "db_path": str(ROOT / "selhoz-bot.db"),
    "timezone": "Europe/Minsk",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "qwen2.5-coder:14b",
    "ollama_timeout": 180,
    "ollama_num_ctx": 8192,
    "ollama_temperature": 0.2,
    "max_question_chars": 2000,
    "max_sources": 5,
    "context_chars": 12000,
    # Очередь запросов: сколько подписчиков модель обслуживает
    # параллельно. Ollama на одной машине может всё равно
    # сериализовать генерацию, очередь честно показывает место.
    "queue_workers": 2,
    "max_parallel_requests": 2,
    "queue_notice_threshold": 1,
    "default_language": "auto",  # auto = язык вопроса, или ru/en/pl/es
    "escalation_notify_admin": True,
    "plans": DEFAULT_PLANS,
}

_ENV = {
    "telegram_token": "SELHOZ_BOT_TOKEN",
    "admin_chat_id": "SELHOZ_BOT_ADMIN_CHAT_ID",
    "support_contact": "SELHOZ_BOT_SUPPORT_CONTACT",
    "db_path": "SELHOZ_BOT_DB",
    "timezone": "SELHOZ_BOT_TIMEZONE",
    "ollama_url": "OLLAMA_HOST",
    "ollama_model": "OLLAMA_MODEL",
    "queue_workers": "SELHOZ_BOT_QUEUE_WORKERS",
}


def load_config(path=None, env=None):
    env = os.environ if env is None else env
    config = dict(DEFAULTS)
    config["plans"] = {k: dict(v) for k, v in DEFAULT_PLANS.items()}
    path = Path(path or env.get("SELHOZ_BOT_CONFIG")
                or ROOT / "config_local.json")
    explicit_keys = set()
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        explicit_keys = set(data)
        for key, value in data.items():
            if key == "plans" and isinstance(value, dict):
                for plan, limits in value.items():
                    config["plans"][plan] = dict(limits)
            else:
                config[key] = value
    for key, env_name in _ENV.items():
        if env.get(env_name):
            config[key] = env[env_name]
    config["admin_chat_id"] = int(config.get("admin_chat_id") or 0)
    for key in ("ollama_timeout", "ollama_num_ctx", "max_question_chars",
                "max_sources", "context_chars", "queue_workers",
                "max_parallel_requests", "queue_notice_threshold"):
        config[key] = int(config.get(key) or DEFAULTS[key])
    # max_parallel_requests — понятный алиас лимита параллельности:
    # если задан только он, он и определяет число воркеров очереди.
    if "max_parallel_requests" in explicit_keys and \
            "queue_workers" not in explicit_keys and \
            not env.get("SELHOZ_BOT_QUEUE_WORKERS"):
        config["queue_workers"] = config["max_parallel_requests"]
    config["queue_workers"] = max(1, int(config["queue_workers"]))
    config["max_parallel_requests"] = config["queue_workers"]
    config["ollama_temperature"] = float(config["ollama_temperature"])
    if not str(config["ollama_url"]).startswith(("http://", "https://")):
        config["ollama_url"] = "http://" + str(config["ollama_url"])
    db_path = Path(str(config["db_path"])).expanduser()
    if not db_path.is_absolute():
        db_path = ROOT / db_path
    config["db_path"] = str(db_path)
    config["_config_path"] = str(path)
    return config


def require_runtime_config(config):
    """Ошибки, с которыми бот запускать нельзя. Пустой список = можно."""
    errors = []
    if not config.get("telegram_token"):
        errors.append("нет токена бота: SELHOZ_BOT_TOKEN или "
                      "telegram_token в config_local.json")
    if not config.get("admin_chat_id"):
        errors.append("нет admin_chat_id: SELHOZ_BOT_ADMIN_CHAT_ID или "
                      "admin_chat_id в config_local.json")
    return errors
