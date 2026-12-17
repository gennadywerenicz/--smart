"""Параметры генерации на примере локальной Ollama и облачного API.

Набор и смысл параметров зависят от провайдера и модели: проверяйте
документацию конкретной модели, а не переносите числа вслепую.
Ключ API — только из переменной окружения, не в коде.
"""
import os

import requests

# Для кода: низкая температура, лимит ответа. Для идей: выше.
CODE_OPTIONS = {"temperature": 0.1, "top_p": 0.9, "num_predict": 1000}
IDEA_OPTIONS = {"temperature": 0.8, "top_p": 0.95, "num_predict": 500}


def ask_ollama(prompt: str, options: dict, model: str = "qwen2.5-coder:7b") -> str:
    r = requests.post(
        os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434") + "/api/generate",
        json={"model": model, "prompt": prompt, "stream": False,
              "options": options},
        timeout=120,
    )
    r.raise_for_status()
    return r.json().get("response", "")


def ask_cloud(prompt: str, temperature: float = 0.1, max_tokens: int = 2000) -> str:
    """Облачный вариант. Нужен пакет openai и OPENAI_API_KEY в окружении.
    Доступность сервиса, цены и условия аккаунта проверяйте заранее."""
    from openai import OpenAI

    client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
    r = client.chat.completions.create(
        model=os.environ.get("AI_MODEL", "gpt-4o-mini"),
        temperature=temperature,
        max_tokens=max_tokens,
        messages=[
            {"role": "system",
             "content": "Ты инженер по STM32G474. Если не знаешь — скажи, что не знаешь."},
            {"role": "user", "content": prompt},
        ],
        timeout=60,
    )
    return r.choices[0].message.content or ""


if __name__ == "__main__":
    print(ask_ollama("Функция чтения ADC1 на STM32G474, только код C.",
                     CODE_OPTIONS))
