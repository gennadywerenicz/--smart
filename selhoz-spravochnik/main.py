#!/usr/bin/env python3
"""selhoz-spravochnik — справочник сельского хозяйства РБ/РФ для Debian.

Меню: Растения / Животные -> категория -> вид -> раздел.
Поиск по названию, симптому и проблеме. Журнал заметок.
Чистый Python без зависимостей.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from selhoz.core import (GROUPS, all_species, egg_cost, find_species,
                         journal_add, journal_read, load_catalog, meat_cost,
                         milk_cost, search)

PAGE = 20  # пунктов меню на страницу


def ask(prompt="> "):
    try:
        return input(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        print()
        return "0"


def is_back(text):
    return text in ("0", "назад", "q", "выход", "")


def choose(title, items, footer=""):
    """Меню с постраничным выводом. items: [(подпись, значение), ...].

    Возвращает значение или None при возврате назад.
    """
    page = 0
    while True:
        print()
        print(title)
        print("-" * min(len(title), 60))
        start = page * PAGE
        chunk = items[start:start + PAGE]
        for i, (label, _value) in enumerate(chunk, start=start + 1):
            print(f"  {i}. {label}")
        nav = []
        if start + PAGE < len(items):
            nav.append("n — дальше")
        if page > 0:
            nav.append("p — предыдущая страница")
        nav.append("0 — назад")
        print("  " + ", ".join(nav))
        if footer:
            print(footer)
        answer = ask()
        if answer.lower() == "n" and start + PAGE < len(items):
            page += 1
            continue
        if answer.lower() == "p" and page > 0:
            page -= 1
            continue
        if is_back(answer):
            return None
        if answer.isdigit():
            num = int(answer)
            if 1 <= num <= len(items):
                return items[num - 1][1]
        print("Не понял. Введи номер пункта или 0 для возврата.")


def show_section(species, section_title):
    for title, body in species.sections:
        if title == section_title:
            print()
            print(f"=== {species.title} — {title} ===")
            print(body if body else "(раздел пуст)")
            return
    print("Такого раздела нет.")


def species_menu(species):
    while True:
        items = [(title, title) for title, _body in species.sections]
        items.append(("Весь вид целиком", "__all__"))
        items.append(("Добавить заметку в журнал", "__note__"))
        choice = choose(
            f"{species.group_title} / {species.category_title} / {species.title}",
            items,
        )
        if choice is None:
            return
        if choice == "__all__":
            for title, _body in species.sections:
                show_section(species, title)
        elif choice == "__note__":
            text = ask("Заметка: ")
            if text:
                journal_add(text, species.slug)
                print("Записано в журнал.")
        else:
            show_section(species, choice)


def category_menu(catalog, group):
    while True:
        categories = catalog[group]
        items = []
        for cat, species_list in categories.items():
            title = species_list[0].category_title
            items.append((f"{title} ({len(species_list)})", cat))
        choice = choose(GROUPS[group] + " — категории", items)
        if choice is None:
            return
        while True:
            species_items = [(sp.title, sp) for sp in categories[choice]]
            sp = choose(
                f"{GROUPS[group]} / {categories[choice][0].category_title}",
                species_items,
            )
            if sp is None:
                break
            species_menu(sp)


def search_menu(catalog):
    print()
    print("Поиск по названию, симптому или проблеме.")
    print("Примеры: мастит, инкубация уток, фитофтора, pH голубики, окрол")
    query = ask("Что ищем: ")
    if is_back(query):
        return
    results = search(catalog, query)
    if not results:
        print("Ничего не нашлось. Попробуй другое слово, например название вида.")
        return
    items = []
    for sp, section, _score in results:
        label = f"{sp.title} ({sp.category_title})"
        if section:
            label += f" — раздел «{section}»"
        items.append((label, (sp, section)))
    choice = choose(f"Нашлось по запросу «{query}»", items)
    if choice is None:
        return
    sp, section = choice
    if section:
        show_section(sp, section)
    species_menu(sp)


def journal_menu():
    entries = journal_read()
    print()
    if not entries:
        print("Журнал пуст. Заметки добавляются из меню вида.")
    else:
        print(f"Журнал заметок ({len(entries)}):")
        for entry in entries[-30:]:
            mark = f" [{entry['species']}]" if entry.get("species") else ""
            print(f"  {entry['time']}{mark} {entry['text']}")
    text = ask("Новая заметка (Enter — назад): ")
    if text and not is_back(text):
        journal_add(text)
        print("Записано в журнал.")


def ask_float(prompt):
    while True:
        text = ask(prompt).replace(",", ".")
        if is_back(text):
            return None
        try:
            return float(text)
        except ValueError:
            print("Нужно число, например 12 или 2.5. 0 — назад.")


def show_cost(title, result, unit):
    print()
    print(title)
    print(f"  Корм: {result['feed_cost']:.2f}")
    print(f"  Всего расходов: {result['total_cost']:.2f}")
    print(f"  Себестоимость {unit}: {result['per_unit']:.2f}")
    print(f"  Доля корма в себестоимости: {result['feed_share_pct']:.0f}%")
    print("  Цены твои, программа считает только арифметику.")
    print("  Свой труд, падёж и амортизацию добавляй в прочие расходы,")
    print("  иначе себестоимость получится красивой, но лживой.")


def calculator_menu():
    while True:
        choice = choose("Калькулятор себестоимости (цены вводишь свои)", [
            ("Яйцо", "egg"),
            ("Литр молока", "milk"),
            ("Килограмм привеса мяса", "meat"),
        ])
        if choice is None:
            return
        try:
            if choice == "egg":
                feed_g = ask_float("Корма несушке в день, грамм: ")
                days = ask_float("Дней периода: ")
                eggs = ask_float("Яиц за период, штук: ")
                price = ask_float("Цена корма за кг: ")
                other = ask_float("Прочие расходы за период: ")
                if None in (feed_g, days, eggs, price, other):
                    continue
                show_cost("Яйцо", egg_cost(feed_g, days, eggs, price, other),
                          "одного яйца")
            elif choice == "milk":
                feed_kg = ask_float("Корма в день, кг (в пересчёте на цену): ")
                price = ask_float("Средняя цена кг корма: ")
                liters = ask_float("Удой в день, литров: ")
                other = ask_float("Прочие расходы в день: ")
                if None in (feed_kg, price, liters, other):
                    continue
                show_cost("Молоко", milk_cost(feed_kg, price, liters, other),
                          "литра молока")
            else:
                conversion = ask_float("Конверсия: кг корма на кг привеса: ")
                gain = ask_float("Привес за период, кг: ")
                price = ask_float("Цена корма за кг: ")
                other = ask_float("Прочие расходы за период: ")
                if None in (conversion, gain, price, other):
                    continue
                show_cost("Мясо",
                          meat_cost(conversion, gain, price, other),
                          "кг привеса")
        except ValueError as err:
            print(f"Ошибка ввода: {err}")


def interactive(catalog):
    counts = {g: sum(len(v) for v in catalog[g].values()) for g in GROUPS}
    print("Сельхоз-справочник РБ/РФ")
    print(f"Животных видов: {counts['zhivotnye']}, растений: {counts['rasteniya']}, "
          f"деревенской базы: {counts.get('derevnya', 0)}.")
    print("Нормы — ориентиры. Лечение справочно: дозы лекарств по назначению")
    print("ветеринара и инструкции препарата, сроки ожидания проверяй обязательно.")
    while True:
        choice = choose("Главное меню", [
            (f"Животные ({counts['zhivotnye']} видов)", "zhivotnye"),
            (f"Растения ({counts['rasteniya']} видов)", "rasteniya"),
            (f"Деревенская база знаний ({counts.get('derevnya', 0)} разделов)", "derevnya"),
            ("Поиск по названию, симптому, проблеме", "search"),
            ("Калькулятор себестоимости (яйцо, молоко, мясо)", "calc"),
            ("Журнал заметок", "journal"),
        ], footer="Идея: Геннадий Веренич · Реализация: Muse")
        if choice is None:
            print("До свидания.")
            return
        if choice in GROUPS:
            category_menu(catalog, choice)
        elif choice == "search":
            search_menu(catalog)
        elif choice == "calc":
            calculator_menu()
        elif choice == "journal":
            journal_menu()


def cmd_list(catalog):
    for group, categories in catalog.items():
        print(f"{GROUPS[group]}:")
        for cat, species_list in categories.items():
            print(f"  {species_list[0].category_title} ({len(species_list)}):")
            for sp in species_list:
                print(f"    {sp.slug} — {sp.title} [{len(sp.sections)} разделов]")


def main(argv):
    catalog = load_catalog()
    if len(argv) > 1:
        cmd = argv[1]
        if cmd == "list":
            cmd_list(catalog)
            return 0
        if cmd == "calc":
            calculator_menu()
            return 0
        if cmd == "search" and len(argv) > 2:
            for sp, section, _score in search(catalog, " ".join(argv[2:])):
                print(f"{sp.slug} — {sp.title} ({sp.category_title})"
                      + (f" — {section}" if section else ""))
            return 0
        if cmd == "show" and len(argv) > 2:
            sp = find_species(catalog, argv[2])
            if sp is None:
                print("Вид не найден. Список: selhoz list")
                return 1
            if len(argv) > 3:
                wanted = " ".join(argv[3:]).lower()
                for title, _body in sp.sections:
                    if wanted in title.lower():
                        show_section(sp, title)
                        return 0
                print("Разделы:", ", ".join(t for t, _ in sp.sections))
                return 1
            for title, _body in sp.sections:
                show_section(sp, title)
            return 0
        print("Команды: selhoz | selhoz list | selhoz search <слова> | "
              "selhoz show <вид> [раздел] | selhoz calc")
        return 1
    interactive(catalog)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
