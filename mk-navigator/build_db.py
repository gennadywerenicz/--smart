#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Пересобрать встроенную базу знаний (учебник + методики + знания).
Пользовательские мануалы не трогаются. Запуск: python3 build_db.py"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mknav import db

if __name__ == "__main__":
    conn = db.connect()
    db.build_base(conn)
    st = db.stats(conn)
    print(f"Итого в базе: источников {st['sources']}, "
          f"фрагментов {st['chunks']}, по видам {st['by_kind']}.")
    conn.close()
