"""Пресеты генерации и вызов локальной Ollama (модуль 29, файл 01).

Главное: num_ctx ставить явно. Ollama по умолчанию даёт 4096, и начало
длинного задания молча выпадает из контекста. Модель и адрес — из
окружения: OLLAMA_MODEL (по умолчанию qwen2.5-coder:14b), OLLAMA_URL.
Ключ облачного API — только из переменной окружения, не в коде.

Проверка без сети и модели:  python3 params.py --selftest
"""
import os
import sys

# Для кода: низкая температура, широкий контекст, фиксированный seed.
CODE_OPTIONS = {"temperature": 0.1, "top_p": 0.9, "num_ctx": 8192,
                "num_predict": 1500, "seed": 42, "repeat_penalty": 1.0}
# Ревью/аудит: ноль случайности, контекст шире — факты важнее формы.
REVIEW_OPTIONS = {"temperature": 0.0, "top_p": 0.9, "num_ctx": 16384,
                  "num_predict": 2000, "seed": 42, "repeat_penalty": 1.0}
# Идеи: разброс нужен, контекст малый, seed менять между заходами.
IDEA_OPTIONS = {"temperature": 0.8, "top_p": 0.95, "num_ctx": 4096,
                "num_predict": 800, "repeat_penalty": 1.1}

SYSTEM = (
    "Ты инженер по STM32G474. Отвечай по данным из задания и контекста. "
    "Если данных не хватает, не выдумывай: ответь одной строкой "
    "NEED_INFO: <чего не хватает>, NEED_CHOICE: <A> | <B> или "
    "NEED_MANUAL: <какой документ нужен> — и больше ничего."
)


def ask_ollama(prompt: str, options: dict, model: str = None,
               system: str = SYSTEM, timeout: int = 120) -> str:
    """Один запрос к Ollama. Таймаут обязателен: 14B на CPU медленная,
    но зависание без таймаута — худший режим отказа агента."""
    import requests

    model = model or os.environ.get("OLLAMA_MODEL", "qwen2.5-coder:14b")
    url = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
    r = requests.post(
        url + "/api/generate",
        json={"model": model, "system": system, "prompt": prompt,
              "stream": False, "options": options},
        timeout=timeout,
    )
    r.raise_for_status()
    data = r.json()
    # prompt_eval_count / eval_count — фактический бюджет токенов входа
    # и выхода; по ним калибровать num_ctx, а не по формуле про слова.
    return data.get("response", "")


def ask_cloud(prompt: str, temperature: float = 0.1,
              max_tokens: int = 2000) -> str:
    """Облачный вариант. Нужен пакет openai и OPENAI_API_KEY в окружении.
    Доступность сервиса, цены и условия аккаунта проверяйте заранее.
    Набор и смысл параметров у провайдеров различаются."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    r = client.chat.completions.create(
        model=os.environ.get("AI_MODEL", "gpt-4o-mini"),
        temperature=temperature,
        max_tokens=max_tokens,
        messages=[{"role": "system", "content": SYSTEM},
                  {"role": "user", "content": prompt}],
        timeout=60,
    )
    return r.choices[0].message.content or ""


def selftest() -> None:
    for name, opts in [("CODE", CODE_OPTIONS), ("REVIEW", REVIEW_OPTIONS),
                       ("IDEA", IDEA_OPTIONS)]:
        assert 0.0 <= opts["temperature"] <= 1.0, name
        assert opts["num_ctx"] >= 4096, name
        assert opts["num_predict"] > 0, name
    assert CODE_OPTIONS["temperature"] < IDEA_OPTIONS["temperature"]
    assert REVIEW_OPTIONS["temperature"] == 0.0
    assert "NEED_INFO" in SYSTEM and "NEED_MANUAL" in SYSTEM
    print("params selftest OK:", {k: v["temperature"] for k, v in
          [("code", CODE_OPTIONS), ("review", REVIEW_OPTIONS),
           ("idea", IDEA_OPTIONS)]})


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        selftest()
    else:
        print(ask_ollama("Функция чтения ADC1 на STM32G474, только код C.",
                         CODE_OPTIONS))
