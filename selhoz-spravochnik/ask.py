#!/usr/bin/env python3
"""Вопрос локальной модели по базе сельхоз-справочника.

По образцу mk-coder-db: скрипт ищет фрагменты в SQLite FTS5 базе,
подставляет их в промт с железным правилом отвечать только по базе
и честно говорить, если в базе нет. Модель отвечает по-русски со
ссылками [номер] на фрагменты, вид и раздел.

Примеры:
    python3 ask.py "сколько сена съедает лошадь зимой"
    python3 ask.py --no-model "варроа зимовка пчёл"
    SELHOZ_MODEL=qwen2.5:14b python3 ask.py "когда пасынковать помидоры"

Без Ollama или с --no-model скрипт просто показывает найденные
фрагменты с источниками: база работает и без модели.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from selhoz.knowledge_db import DB_PATH, build_database, search_db

MODEL = os.environ.get("SELHOZ_MODEL", "qwen2.5-coder:14b")
OLLAMA_URL = os.environ.get("SELHOZ_OLLAMA_URL", "http://127.0.0.1:11434")
OLLAMA_TIMEOUT_S = 600

# Системный промт английский, как в mk-coder-db: модель держит его
# надёжнее. Ответ — русский, только по выданным фрагментам.
SYSTEM_PROMPT = """You answer a human question about farming and village
household ONLY from the reference fragments given to you in this
request. The fragments are in Russian; answer in Russian.

IRON RULES:
1. Do not fantasize and do not use your own memory. If the given
   fragments do not contain the answer, say honestly in Russian:
   "В базе справочника этого нет" and name what section or species
   should be added. Never fill the gap from your own knowledge.
2. If the fragments answer only part of the question, answer that
   part and honestly list what is absent from the database.
3. Every claim must cite the fragments you used as [number], and
   name the species and section, for example:
   [12] Пчёлы — Зимовка. Citing a fragment that was not given to
   you is a protocol violation.
4. The reference is informational, showing the reference capabilities,
   not an instruction to repeat: direct treatment, surgery, slaughter,
   chemical treatments and dangerous work to specialists (vet,
   agronomist, electrician, stove mason); quarantine diseases mean
   isolation and the veterinary service immediately. Preparations and
   medicines only per label, registration and vet prescription.
5. Do not invent numbers, doses, varieties, breeds or dates. A
   number that is not in the fragments is missing information.
5. Medicine and pesticide doses: only if the fragment itself says
   "по инструкции препарата / по назначению ветеринара", repeat
   exactly that. Never invent a dose.
6. Be concrete: numbers, seasons, order of work from the fragments.
   No filler, no praise.
7. If the question is about a sick animal, a quarantine disease or
   a person stung/bitten with danger signs, and the fragments say
   to call a veterinarian or ambulance, put that first."""


def build_prompt(question, fragments):
    """Собирает пользовательский промт: вопрос + фрагменты с номерами."""
    parts = [f"Вопрос человека: {question}", "",
             "Фрагменты базы справочника (отвечай только по ним):"]
    for frag in fragments:
        parts.append(
            f"\n[{frag['id']}] {frag['title']} — {frag['section']}\n"
            f"{frag['text']}"
        )
    parts.append(
        "\nОтветь по-русски только по этим фрагментам, со ссылками "
        "[номер] и названием вида и раздела. Если ответа во фрагментах "
        "нет, честно скажи: в базе справочника этого нет."
    )
    return "\n".join(parts)


def ollama_chat(system, user, model=MODEL, url=OLLAMA_URL):
    payload = {
        "model": model,
        "stream": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "options": {"temperature": 0.1, "top_p": 0.9,
                    "num_ctx": 8192, "num_predict": 1536, "seed": 42},
    }
    req = urllib.request.Request(
        url.rstrip("/") + "/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=OLLAMA_TIMEOUT_S) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["message"]["content"]


def show_fragments(fragments):
    for frag in fragments:
        print(f"\n[{frag['id']}] {frag['title']} — {frag['section']}")
        print(frag["text"])


def answer(question, limit=8, use_model=True, model=MODEL, chat=None):
    """Ищет фрагменты и, если можно, спрашивает модель.

    chat — подменяемый клиент для тестов: chat(system, user) -> str.
    Возвращает (текст_ответа_или_None, фрагменты).
    """
    if not os.path.exists(DB_PATH):
        build_database()
    fragments = search_db(question, limit=limit)
    if not fragments:
        return None, fragments
    if not use_model:
        return None, fragments
    chat = chat or (lambda system, user: ollama_chat(system, user, model))
    text = chat(SYSTEM_PROMPT, build_prompt(question, fragments))
    return text, fragments


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Ask the selhoz reference base via a local model. Concept & Creative Director: Gennady Werenicz · System Architecture & Implementation: Muse")
    parser.add_argument("question", nargs="+", help="вопрос своими словами")
    parser.add_argument("--no-model", action="store_true",
                        help="только показать найденные фрагменты")
    parser.add_argument("--model", default=MODEL,
                        help="модель Ollama, по умолчанию %(default)s")
    parser.add_argument("--limit", type=int, default=8,
                        help="сколько фрагментов давать модели")
    args = parser.parse_args(argv)
    question = " ".join(args.question)
    try:
        text, fragments = answer(question, limit=args.limit,
                                 use_model=not args.no_model,
                                 model=args.model)
    except (urllib.error.URLError, KeyError, TypeError) as err:
        print(f"Модель недоступна ({err}). Показываю фрагменты базы:")
        text, fragments = answer(question, limit=args.limit,
                                 use_model=False)
    if not fragments:
        print("В базе справочника этого нет: поиск ничего не нашёл.")
        print("Попробуй другие слова или добавь раздел в data/ и "
              "пересобери базу: python3 build_db.py")
        return 1
    if text:
        print(text)
        print("\nИсточники из базы:")
        for frag in fragments:
            print(f"  [{frag['id']}] {frag['title']} — {frag['section']}")
    else:
        show_fragments(fragments)
    return 0


if __name__ == "__main__":
    sys.exit(main())
