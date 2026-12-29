# -*- coding: utf-8 -*-
"""Собрать три примера из файлов ответов и карточки кирпичей.

Запуск из корня архива: python3 tools/build_examples.py
Примеры пересобираются с чистого листа; ответы лежат рядом *.answers.txt.
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mktree.engine import gate, new_state, run_answers
from mktree.render import write_cards, write_project

EXAMPLES = [
    ("ntc-fan", "Контроллер вентилятора по температуре"),
    ("pwm-generator-auto", "Генератор PWM для автоэлектрики"),
    ("can-logger", "CAN-логгер автомобиля"),
]


def main():
    write_cards(os.path.join(ROOT, "docs", "cards"))
    for name, title in EXAMPLES:
        with open(os.path.join(ROOT, "examples", name + ".answers.txt"),
                  encoding="utf-8") as f:
            tokens = [ln.strip() for ln in f
                      if ln.strip() and not ln.strip().startswith("#")]
        state = new_state(title)
        run_answers(state, tokens)
        ok, reasons = gate(state)
        out = os.path.join(ROOT, "examples", name)
        if os.path.isdir(out):
            shutil.rmtree(out)
        write_project(state, out)
        print("%s: ворота %s, кирпичей %d, цифр %d %s"
              % (name, "ОТКРЫТЫ" if ok else "ЗАКРЫТЫ", len(state["bricks"]),
                 len(state["params"]), reasons or ""))
        if not ok:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
