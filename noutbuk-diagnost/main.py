#!/usr/bin/env python3
"""noutbuk-diagnost — диагностика и ремонт ноутбуков 2005+ по шагам.
Идея: Gennady Werenicz. Меню по-русски, методики файлами, журнал ремонтов.
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from noutbuk.core import (TYPES, SYMPTOMS, all_methods, filter_methods,
                          search_methods, symptom_search, extract_checklist,
                          Protocol, Journal)

def ask(prompt):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print("\nВыход, прогресс по протоколу не сохранён.")
        raise SystemExit(0)

def choose(title, options):
    print("\n" + title)
    for i, (_, name) in enumerate(options, 1):
        print(f"  {i}. {name}")
    print("  0. Назад")
    while True:
        s = ask("Номер: ")
        if s in ("0", "назад", ""):
            return None
        if s.isdigit() and 1 <= int(s) <= len(options):
            return options[int(s) - 1]
        print("Не понял. Введи номер из списка или 0 назад.")

def run_method(method, laptop, symptom):
    print(f"\n=== {method['title']} ===")
    steps = extract_checklist(method["path"])
    if not steps:
        print(method["path"].read_text(encoding="utf-8"))
        return
    proto = Protocol(laptop, symptom, method["title"])
    print("Идём по чек-листу. На каждом шаге напиши результат, "
          "«пропуск» или «стоп».")
    for i, step in enumerate(steps, 1):
        print(f"\nШаг {i}/{len(steps)}: {step}")
        r = ask("Результат: ")
        if r.lower() == "стоп":
            break
        proto.add(step, r or "без записи")
    print("\n" + proto.text())
    if ask("Сохранить в журнал ремонтов? (да/нет): ").lower().startswith("д"):
        concl = ask("Вывод: ")
        parts = ask("Детали: ")
        cost = ask("Стоимость: ")
        rec = Journal().save(proto, concl, parts, cost)
        print("Сохранено:", rec["file"])

def menu():
    print("noutbuk-diagnost — ремонт ноутбуков не старше 2005 года.")
    print("Сначала базовые проверки, потом приговор детали цифрами.")
    laptop = ask("Ноутбук (марка, модель, плата если знаешь): ") or "не указан"
    while True:
        print("\nГлавное меню:")
        print("  1. Диагностика по типу и симптому")
        print("  2. Поиск по жалобе свободными словами")
        print("  3. Список всех методик")
        print("  4. Журнал ремонтов")
        print("  0. Выход")
        s = ask("Номер: ")
        if s in ("0", ""):
            return
        if s == "1":
            t = choose("Какой ноутбук?", TYPES)
            if not t:
                continue
            sym = choose("Что случилось?", SYMPTOMS)
            if not sym:
                continue
            methods = filter_methods(t[0], sym[0])
            if not methods:
                print("Методик под эту пару нет, попробуй общую проверку.")
                continue
            m = choose("Методика:", [(x["file"], x["title"]) for x in methods])
            if m:
                run_method(next(x for x in methods if x["file"] == m[0]),
                           laptop, sym[1])
        elif s == "2":
            q = ask("Жалоба своими словами: ")
            hits = symptom_search(q)
            if not hits:
                print("Ничего не нашёл, попробуй короче.")
                continue
            for i, (m, words) in enumerate(hits, 1):
                print(f"  {i}. {m['title']}  (совпало: {', '.join(words)})")
            n = ask("Номер методики или 0 назад: ")
            if n.isdigit() and 1 <= int(n) <= len(hits):
                run_method(hits[int(n) - 1][0], laptop, q)
        elif s == "3":
            for m in all_methods():
                print("-", m["title"])
        elif s == "4":
            q = ask("Поиск по журналу (пусто — последние): ")
            for r in Journal().records(q):
                print(r["date"], r["laptop"], "->", r["conclusion"])
        else:
            print("Не понял. Введи номер из меню.")

def main(argv):
    if not argv:
        menu(); return 0
    cmd, rest = argv[0], argv[1:]
    if cmd == "list":
        for m in all_methods():
            print(m["file"], "—", m["title"])
    elif cmd == "search" and rest:
        for m in search_methods(" ".join(rest)):
            print(m["file"], "—", m["title"])
    elif cmd == "symptom" and rest:
        q = " ".join(rest)
        for m, words in symptom_search(q):
            print(m["title"], "| совпало:", ", ".join(words))
    elif cmd == "journal":
        for r in Journal().records(" ".join(rest)):
            print(r["date"], r["laptop"], "->", r["conclusion"])
    elif cmd in ("help", "-h", "--help"):
        print("noutbuk-diagnost: ремонт ноутбуков по шагам.\n"
              "  nbdiag                 меню\n"
              "  nbdiag list            список методик\n"
              "  nbdiag search BIOS     поиск словом\n"
              "  nbdiag symptom не включается нет изображения\n"
              "  nbdiag journal         журнал ремонтов")
    else:
        print("Не знаю такой команды. nbdiag help")
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
