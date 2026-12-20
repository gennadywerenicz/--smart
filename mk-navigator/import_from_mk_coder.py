#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Перенести документацию из mk-coder-db в базу mk-navigator.

По умолчанию ищет ../mk-coder-db/data/mk.db рядом с папкой навигатора:
  python3 import_from_mk_coder.py
  python3 import_from_mk_coder.py --source ~/mk-coder-db/data/mk.db
  python3 import_from_mk_coder.py --dry-run

Переносятся заводские мануалы и локальные документы mk-coder, которых
нет в навигаторе; учебник и knowledge/ не дублируются. После переноса
data/knowledge.db содержит заводские мануалы: в публичный репозиторий
её публиковать нельзя (см. .gitignore и README).
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mknav import db

BASE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_SOURCE = os.path.join(
    os.path.dirname(BASE), "mk-coder-db", "data", "mk.db")


def main():
    p = argparse.ArgumentParser(
        description="Импорт документации из базы mk-coder-db")
    p.add_argument("--source", default=DEFAULT_SOURCE,
                   help="путь к data/mk.db из mk-coder-db")
    p.add_argument("--dry-run", action="store_true",
                   help="показать, что будет, ничего не писать")
    a = p.parse_args()
    conn = db.connect()
    try:
        before = db.stats(conn)
        try:
            r = db.import_from_mk_coder(conn, a.source, dry_run=a.dry_run)
        except ImportError as e:
            sys.exit(str(e))
        for d in r["details"]:
            meta = " ".join(x for x in [
                d["vendor"], d["doc_id"],
                ("rev " + d["revision"]) if d["revision"] else ""] if x)
            print(f"{d['status']}: [{d['kind']}] {d['title']}"
                  + (f" ({meta})" if meta else "")
                  + f" — фрагментов {d['chunks']}"
                  + (f", страниц {d['pages']}" if d["pages"] else ""))
        after = db.stats(conn)
        print(f"Добавлено источников {r['added_sources']}, "
              f"фрагментов {r['added_chunks']}; заменено "
              f"{r['replaced_sources']}/{r['replaced_chunks']}; "
              f"дублей пропущено {r['skipped_sources']}/"
              f"{r['skipped_chunks']}.")
        print(f"Не дублировались учебник и knowledge mk-coder: "
              f"источников {r['excluded_sources']}, "
              f"фрагментов {r['excluded_chunks']} "
              f"(уже есть в навигаторе).")
        print(f"База: было источников {before['sources']}, фрагментов "
              f"{before['chunks']}; стало {after['sources']} и "
              f"{after['chunks']}, по видам {after['by_kind']}.")
        if a.dry_run:
            print("dry-run: база не изменена.")
        else:
            print("ВНИМАНИЕ: data/knowledge.db теперь содержит заводские "
                  "мануалы. В публичный репозиторий её не публиковать.")
    finally:
        conn.close()


if __name__ == "__main__":
    main()
