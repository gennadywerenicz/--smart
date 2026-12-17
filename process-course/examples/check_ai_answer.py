#!/usr/bin/env python3
"""Структурная проверка ответа ИИ перед использованием в прошивке.

Проверка не устанавливает истинность: она ищет признаки, что ответ можно
проверить (код, ссылка на источник/даташит, план проверки на железе) и
известные выдуманные имена. Слова неуверенности («возможно») не бракуются:
честная неуверенность лучше уверенной выдумки. Истинность регистров и
функций проверяют по даташиту и заголовкам HAL вручную.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field

# Имена, которых нет в HAL STM32G4 и которые модели часто выдумывают.
# Список расширяют под свой чип, сверяясь с заголовками, а не по памяти.
KNOWN_FAKE = (
    "HAL_TIM_SetDeadTime",
    "HAL_ADC_SetDeadTime",
    "HAL_GPIO_ToggleFast",
)


@dataclass
class Report:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors


def check_ai_answer(answer: str, known_fake: tuple[str, ...] = KNOWN_FAKE) -> Report:
    report = Report()
    low = answer.lower()
    if "```" not in answer and not re.search(r"\b(HAL_|LL_|__HAL_)\w+\s*\(", answer):
        report.errors.append("нет кода: переспросить с просьбой дать код")
    for name in known_fake:
        if name in answer:
            report.errors.append(f"известное выдуманное имя: {name}")
    if not any(w in low for w in ("даташит", "reference manual", "rm0440",
                                  "errata", "заголовок", "header")):
        report.warnings.append("нет ссылки на даташит/RM/заголовок: регистры проверить вручную")
    if not any(w in low for w in ("осцилл", "мульти", "провер", "лог", "измер")):
        report.warnings.append("нет плана проверки на железе: запросить, что измерить")
    if re.search(r"\b(rm\s+-rf|format\s+[a-z]:|del\s+/[sq])\b", low):
        report.errors.append("в ответе команда удаления: не выполнять без разбора вручную")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", nargs="?", help="файл с ответом; без него stdin")
    args = parser.parse_args(argv)
    text = (open(args.file, encoding="utf-8", errors="replace").read()
            if args.file else sys.stdin.read())
    report = check_ai_answer(text)
    for e in report.errors:
        print("ОШИБКА:", e)
    for w in report.warnings:
        print("Предупреждение:", w)
    print("Итог:", "можно проверять дальше по даташиту" if report.ok
          else "не использовать до исправления")
    return 0 if report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
