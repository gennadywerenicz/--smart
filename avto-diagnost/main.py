#!/usr/bin/env python3
"""avto-diagnost — диагностический навигатор неисправностей авто.

Терминальное меню по-русски: тип авто -> характер неисправности ->
методика -> чек-лист по шагам -> протокол. Чистый Python, без зависимостей.
"""
import sys

from avto.core import (Protocol, extract_checklist, filter_methods,
                       list_methods, load_catalog, search_methods, sections)

HV_VEHICLES = {"gibrid48", "hev", "phev", "erev", "ev"}


def ask_choice(title, options):
    """Меню с номерами. Возвращает индекс или None при выходе."""
    print()
    print(title)
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print("  0. Назад / выход")
    while True:
        raw = input("Номер: ").strip().lower()
        if raw in ("0", "выход", "q", ""):
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print("Не понял. Введи номер из списка или 0.")


def pause():
    input("\nEnter — дальше, «выход» — стоп: ")


def show_method(method):
    print(f"\n=== {method.title} ===")
    if method.hv:
        print("ВНИМАНИЕ: высоковольтная тема. Нет мануала модели, обучения "
              "и СИЗ — нет HV-работы, только 12 В и сканер.")
    for title, body in sections(method.text()):
        print(f"\n## {title}\n")
        print(body)
        raw = input("\nEnter — дальше, «выход» — в меню: ").strip().lower()
        if raw in ("выход", "q"):
            return


def run_checklist(method, vehicle_title, symptom_title):
    steps = extract_checklist(method.text())
    if not steps:
        print("В методике нет выделенного чек-листа, показываю целиком.")
        show_method(method)
        return
    print(f"\n=== Чек-лист: {method.title} ===")
    print("Идём по шагам по порядку, не прыгая через проверки.")
    print("Сначала питание и масса, потом цепь, потом потребитель, "
          "блок управления — в самом конце.")
    proto = Protocol(vehicle_title, symptom_title, method.title)
    for i, step in enumerate(steps, 1):
        print(f"\nШаг {i} из {len(steps)}: {step}")
        idx = ask_choice("Результат шага:",
                         ["Норма", "Отклонение", "Пропустить (нет инструмента/условий)"])
        if idx is None:
            break
        result = ["норма", "отклонение", "пропущено"][idx]
        note = input("Заметка (цифры измерения, Enter — без заметки): ").strip()
        proto.add(step, result, note)
        if result == "отклонение":
            print("Отклонение записано. Иди по ветвлению этого шага в методике, "
                  "а не заменой деталей по списку.")
            idx2 = ask_choice("Дальше?", ["Продолжить чек-лист",
                                           "Остановиться на этой ветке и чинить причину"])
            if idx2 != 0:
                break
    path = proto.save()
    print(f"\nПротокол сохранён: {path}")
    print(proto.render())


def pick_method(methods):
    if not methods:
        print("\nМетодик под этот выбор пока нет. Посмотри общий список или поиск.")
        return None
    labels = [m.title + ("  [HV]" if m.hv else "") for m in methods]
    idx = ask_choice("Методика:", labels)
    return methods[idx] if idx is not None else None


def diagnose(catalog, methods):
    vehicles = catalog["vehicle_types"]
    idx = ask_choice("Тип авто:", [v["title"] for v in vehicles])
    if idx is None:
        return
    vehicle = vehicles[idx]
    if vehicle["id"] in HV_VEHICLES:
        print("\nГибрид/электро: сначала HV-безопасность. Стоп-условия: дым, "
              "шипение, запах, нагрев или повреждение тяговой батареи, вода "
              "внутри — людей увести, не заряжать, не вскрывать, вызывать "
              "аварийную службу. Без мануала модели, обучения и СИЗ "
              "HV-работу не делаем.")
        input("Enter — понял, дальше: ")
    symptoms = catalog["symptoms"]
    idx = ask_choice("Характер неисправности:", [s["title"] for s in symptoms])
    if idx is None:
        return
    symptom = symptoms[idx]
    print("\nУточнения (Enter — пропустить):")
    model = input("Марка, модель, год: ").strip()
    if vehicle["id"] in ("benzin", "dizel"):
        detail = input("Впрыск/топливная система, если знаешь: ").strip()
    elif vehicle["id"] in HV_VEHICLES:
        detail = input("Тип батареи (NiMH/LFP/NMC), если знаешь: ").strip()
    else:
        detail = ""
    if model or detail:
        print(f"Записал: {model} {detail}".strip())
    found = filter_methods(methods, vehicle["id"], symptom["id"])
    method = pick_method(found)
    if method is None:
        return
    idx = ask_choice("Что делаем с методикой?",
                     ["Пройти чек-лист по шагам с протоколом",
                      "Читать методику целиком"])
    if idx == 0:
        basic = [m for m in methods if m.filename == "bazovye-proverki.md"]
        if basic and method.filename != "bazovye-proverki.md":
            print("\nСначала базовые проверки: предохранители под нагрузкой, "
                  "батарея, массы, питание. Без них методика врёт.")
            run_checklist(basic[0], vehicle["title"], symptom["title"])
        run_checklist(method, vehicle["title"], symptom["title"])
    elif idx == 1:
        show_method(method)


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    catalog = load_catalog()
    methods = list_methods(catalog)
    if argv and argv[0] == "list":
        for m in methods:
            print(f"{m.filename}: {m.title}" + (" [HV]" if m.hv else ""))
        return 0
    if argv and argv[0] == "search" and len(argv) > 1:
        for m in search_methods(methods, " ".join(argv[1:])):
            print(f"{m.filename}: {m.title}")
        return 0
    print("avto-diagnost — поиск неисправности авто по шагам и чек-листам")
    print("Сначала понять и записать, потом отключать и разбирать.")
    while True:
        idx = ask_choice("Главное меню:", [
            "Диагностика: тип авто -> неисправность -> методика",
            "Все методики списком",
            "Поиск по методикам словом",
            "HV-безопасность гибрид/электро",
        ])
        if idx is None:
            print("Пока.")
            return 0
        if idx == 0:
            diagnose(catalog, methods)
        elif idx == 1:
            method = pick_method(methods)
            if method:
                show_method(method)
        elif idx == 2:
            query = input("Слово для поиска (например MAP, CAN, зарядка): ").strip()
            method = pick_method(search_methods(methods, query))
            if method:
                show_method(method)
        elif idx == 3:
            hv = [m for m in methods if m.filename == "hv-bezopasnost.md"]
            if hv:
                show_method(hv[0])
            else:
                print("Методика HV-безопасности не найдена в methods/.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nОстановлено.")
