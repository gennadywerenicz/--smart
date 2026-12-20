#!/usr/bin/env python3
"""Сборка базы знаний selhoz.db из файлов справочника data/.

Запуск: python3 build_db.py
База собирается из тех же Markdown-файлов, что читает программа-меню,
поэтому второй вариант (база для локальной модели) не расходится
с первым. Пересобирать после каждого изменения данных.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from selhoz.knowledge_db import DB_PATH, build_database


def main():
    species, fragments = build_database()
    print(f"База собрана: {DB_PATH}")
    print(f"Видов и разделов базы: {species}, фрагментов: {fragments}")
    print("Запрос к модели: python3 ask.py \"твой вопрос\"")
    print("Без модели, только фрагменты: python3 ask.py --no-model \"вопрос\"")
    return 0


if __name__ == "__main__":
    sys.exit(main())
