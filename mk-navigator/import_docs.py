#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Импорт документации в базу mk-navigator (как в mk-coder-db).

Примеры:
  python3 import_docs.py ~/docs/RM0440.pdf --vendor ST --doc RM0440 --rev 9
  python3 import_docs.py ~/docs/espressif --vendor Espressif
  python3 import_docs.py ~/docs/RM0440.pdf --dry-run
  python3 import_docs.py --list
PDF требует pdftotext (poppler-utils) или pypdf. Дубли по хэшу
пропускаются; новая ревизия того же файла заменяет старую."""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mknav import db

def main():
    p = argparse.ArgumentParser(description="Импорт документации в mk-navigator")
    p.add_argument("paths", nargs="*", help="файлы или папки")
    p.add_argument("--vendor", default="", help="ST, Espressif...")
    p.add_argument("--doc", default="", help="RM0440, DS12288...")
    p.add_argument("--rev", default="", help="ревизия документа")
    p.add_argument("--lang", default="", help="en, ru...")
    p.add_argument("--dry-run", action="store_true",
                   help="показать, что будет, ничего не писать")
    p.add_argument("--list", action="store_true",
                   help="все источники в базе и выйти")
    a = p.parse_args()
    conn = db.connect()
    if a.list:
        for s in db.list_sources(conn):
            meta = " ".join(x for x in [s["vendor"], s["doc_id"],
                            ("rev " + s["revision"]) if s["revision"] else ""]
                            if x)
            print(f"[{s['kind']}] {s['path']}"
                  + (f" ({meta})" if meta else "")
                  + f" — фрагментов {s['chunks']}"
                  + (f", страниц {s['page_count']}" if s["page_count"] else ""))
        return
    if not a.paths:
        p.error("дай путь к файлу/папке или --list")
    meta = {"vendor": a.vendor, "doc_id": a.doc, "revision": a.rev,
            "language": a.lang}
    try:
        files = db.iter_files([os.path.expanduser(x) for x in a.paths])
    except ImportError as e:
        sys.exit(str(e))
    if not files:
        sys.exit("Файлов не найдено (PDF/.txt/.md).")
    if len(files) > 1 and (a.doc or a.rev):
        print("ВНИМАНИЕ: --doc/--rev для папки игнорируются.")
        meta.update(doc_id="", revision="")
    for f in files:
        try:
            r = db.import_file(conn, f, kind="manual", meta=meta,
                               replace=True, dry_run=a.dry_run)
            print(f"{r['status']}: {r['path']} — фрагментов {r['chunks']}"
                  + (f", страниц {r['pages']}" if r["pages"] else ""))
        except ImportError as e:
            print(f"ОШИБКА: {e}")
    conn.close()

if __name__ == "__main__":
    main()
