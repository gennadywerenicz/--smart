#!/usr/bin/env python3
"""avto-diagnost — диагностический навигатор неисправностей авто.

Дружелюбное терминальное меню по-русски: тип авто -> жалоба или симптом ->
методика -> чек-лист -> протокол и журнал ремонтов. Дополнительно: поиск
свободными словами, ASCII-осциллограммы, калькуляторы падения напряжения и
утечки тока, проверка перед покупкой. Чистый Python, без зависимостей.
"""
import sys

from avto.tariff import (BRANDS, accept_commercial, car_title, choose_brand,
                         choose_car, filter_method_text, parse_car_args,
                         quarterly_report, register_case,
                         load_state, render_tariff, save_state, sto_payment,
                         visible_methods)
from avto.core import (Protocol, RepairJournal, extract_checklist,
                       filter_methods, list_methods, list_oscillograms,
                       load_catalog, parasitic_draw, render_oscillogram,
                       render_parasitic_draw, render_voltage_drop,
                       search_by_symptom, search_methods, sections,
                       voltage_drop)

HV_VEHICLES = {"gibrid48", "hev", "phev", "erev", "ev"}
EXIT_WORDS = {"0", "выход", "назад", "q", "quit", "exit"}


def ask_choice(title, options, hint="", footer=""):
    """Меню с номерами. Возвращает индекс или None при возврате назад."""
    print()
    print(title)
    if hint:
        print(f"Подсказка: {hint}")
    for i, opt in enumerate(options, 1):
        print(f"  {i}. {opt}")
    print("  0. Назад")
    if footer:
        print(footer)
    while True:
        raw = input("Выбери номер и нажми Enter: ").strip().lower()
        if raw in EXIT_WORDS:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(options):
            return int(raw) - 1
        print(f"Не понял ввод «{raw}». Нужно число от 1 до {len(options)} "
              "или 0, чтобы вернуться назад.")


def ask_text(prompt, example=""):
    suffix = f" Например: {example}." if example else ""
    print(f"{prompt}{suffix}")
    print("Enter — пропустить, «назад» — отменить.")
    raw = input("> ").strip()
    if raw.lower() in EXIT_WORDS:
        return None
    return raw


def ask_float(prompt, example="", default=None):
    while True:
        raw = ask_text(prompt, example)
        if raw is None:
            return None
        if raw == "" and default is not None:
            return float(default)
        try:
            return float(raw.replace(",", "."))
        except ValueError:
            print(f"Не понял число «{raw}». Пиши цифрами, можно с запятой: "
                  "например 12,5.")


def show_method(method, state=None):
    print(f"\n=== {method.title} ===")
    if method.hv:
        print("ВНИМАНИЕ: высоковольтная тема. Нет мануала модели, обучения "
              "и СИЗ — нет HV-работы, только 12 В и сканер.")
    text = filter_method_text(method.text(), state) if state else method.text()
    for title, body in sections(text):
        print(f"\n## {title}\n")
        print(body)
        raw = input("\nEnter — следующий раздел, «назад» — в меню: ")
        if raw.strip().lower() in EXIT_WORDS:
            return


def run_checklist(method, vehicle_title, symptom_title, car="", complaint="", state=None):
    if state is not None:
        try:
            register_case(state, method.filename)
            save_state(state)
        except ValueError as exc:
            print(f"\n{exc}")
            return None
    steps = extract_checklist(method.text())
    if not steps:
        print("В этой методике нет отдельного чек-листа. Покажу её целиком, "
              "чтобы ничего не потерять.")
        show_method(method, state=state)
        return None
    print(f"\n=== Чек-лист: {method.title} ===")
    print("Идём по порядку и не прыгаем через проверки.")
    print("Сначала питание и масса, потом цепь, потом потребитель, "
          "блок управления — в самом конце.")
    print("Если инструмента или условий нет, честно выбирай «Пропустить»: "
          "пропуск лучше выдуманной нормы.")
    proto = Protocol(vehicle_title, symptom_title, method.title,
                     car=car, complaint=complaint)
    stopped_early = False
    for i, step in enumerate(steps, 1):
        print(f"\nШаг {i} из {len(steps)}: {step}")
        idx = ask_choice(
            "Что получилось на этом шаге?",
            ["Норма — измерение в пределах методики",
             "Отклонение — цифра или поведение не в норме",
             "Пропустить — нет инструмента, доступа или условий"],
            hint="запиши цифры измерения в заметку, потом по ним будет видно "
                 "причину")
        if idx is None:
            stopped_early = True
            print("Остановились досрочно. Уже записанные шаги не потеряю: "
                  "сохраню протокол и журнал.")
            break
        result = ["норма", "отклонение", "пропущено"][idx]
        note = ask_text("Заметка: цифры измерения, условия, что видел",
                        "14,2 В под нагрузкой, масса 0,03 В")
        proto.add(step, result, note or "")
        if result == "отклонение":
            print("Отклонение записано. Дальше идём по ветвлению этого шага "
                  "в методике, а не меняем детали по списку.")
            idx2 = ask_choice(
                "Продолжать чек-лист или остановиться на этой ветке?",
                ["Продолжить чек-лист",
                 "Остановиться и чинить найденную причину"],
                hint="если причина уже ясна, второй вариант честнее")
            if idx2 != 0:
                stopped_early = True
                break
    conclusion = ask_text("Вывод или найденная причина, если уже есть",
                          "нет питания на PSG, предохранитель целый, "
                          "обрыв в жгуте") or ""
    parts = ask_text("Детали и работы, если уже делал",
                     "зачистил массу, заменил реле") or ""
    cost = ask_text("Стоимость деталей/работы, если важно для журнала",
                    "25 BYN") or ""
    journal = RepairJournal()
    entry = journal.add_protocol(proto, conclusion=conclusion, parts=parts,
                                 cost=cost)
    print(f"\nПротокол сохранён: {entry['protocol']}")
    print(f"Журнал ремонтов: {journal.summary_path}")
    if stopped_early:
        print("Чек-лист пройден не до конца, это отмечено количеством шагов "
              "в журнале.")
    print()
    print(proto.render())
    return proto


def pick_method(methods, title="Методика:"):
    if not methods:
        print("\nПод этот выбор методик не нашёл. Попробуй поиск жалобой "
              "свободными словами или общий список методик.")
        return None
    labels = [m.title + ("  [HV]" if m.hv else "") for m in methods]
    idx = ask_choice(title, labels,
                     hint="HV означает высоковольтную тему и особые "
                          "требования безопасности")
    return methods[idx] if idx is not None else None


def method_action(method, vehicle_title, symptom_title, car="", complaint="", state=None):
    idx = ask_choice(
        "Что делаем с методикой?",
        ["Пройти чек-лист по шагам и записать протокол в журнал",
         "Читать методику целиком по разделам"],
        hint="для реальной машины выбирай чек-лист: останутся цифры и вывод")
    if idx == 0:
        return run_checklist(method, vehicle_title, symptom_title,
                             car=car, complaint=complaint, state=state)
    if idx == 1:
        show_method(method, state=state)
    return None


def diagnose(catalog, methods, state=None):
    vehicles = catalog["vehicle_types"]
    idx = ask_choice("Какой тип авто диагностируем?",
                     [v["title"] for v in vehicles],
                     hint="если не уверен в типе гибрида, выбери ближайший "
                          "и запиши модель в уточнении")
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
    car = ask_text("Марка, модель, год и двигатель", "Astra G 1999 X17DTL")
    if car is None:
        return
    complaint = ask_text("Жалоба своими словами, как говорит владелец",
                         "крутит, но не заводится, дыма нет")
    if complaint is None:
        return
    mode = ask_choice(
        "Как ищем методику?",
        ["По жалобе свободными словами — программа предложит варианты",
         "По списку симптомов — выбрать из готовых пунктов"],
        hint="свободные слова удобнее, когда жалоба не влезает в один пункт")
    if mode is None:
        return
    if mode == 0:
        query = complaint or ask_text("Опиши симптом свободными словами",
                                      "троит на холодную и глохнет")
        if not query:
            print("Пустая жалоба не ищется. Напиши хотя бы два слова: "
                  "что делает машина и когда.")
            return
        found = search_by_symptom(methods, query, vehicle=vehicle["id"])
        if not found:
            print("По этой жалобе уверенных вариантов не нашёл. "
                  "Попробуй список симптомов или поиск словом, например "
                  "MAP, CAN, VP44, утечка.")
            return
        print("\nНашёл варианты по жалобе. Сверху самые похожие:")
        for item in found:
            print(f"  {item['score']:>3}  {item['method'].title}")
            if item["matched"]:
                print(f"       совпало: {', '.join(item['matched'][:6])}")
        method = pick_method([item["method"] for item in found],
                             title="Какая методика ближе к машине?")
        if method is None:
            return
        symptom_title = complaint or "Жалоба свободными словами"
    else:
        symptoms = catalog["symptoms"]
        idx = ask_choice("Характер неисправности:",
                         [s["title"] for s in symptoms],
                         hint="выбирай главный симптом, остальные запишешь "
                              "в жалобе и заметках")
        if idx is None:
            return
        symptom = symptoms[idx]
        symptom_title = symptom["title"]
        found = filter_methods(methods, vehicle["id"], symptom["id"])
        method = pick_method(found)
        if method is None:
            return
    basic = [m for m in methods if m.filename == "bazovye-proverki.md"]
    if basic and method.filename != "bazovye-proverki.md":
        idx = ask_choice(
            "Сначала базовые проверки?",
            ["Да, сначала предохранители, батарея, массы и питание",
             "Нет, сразу выбранная методика"],
            hint="без питания и массы методика может врать")
        if idx == 0:
            run_checklist(basic[0], vehicle["title"], symptom_title,
                          car=car, complaint=complaint, state=state)
        elif idx is None:
            return
    method_action(method, vehicle["title"], symptom_title,
                  car=car, complaint=complaint, state=state)


def symptom_search_menu(methods, state=None):
    query = ask_text("Опиши симптом свободными словами",
                     "не заводится, стартер крутит, дыма нет")
    if not query:
        print("Пустой запрос не ищу. Напиши жалобу обычными словами.")
        return
    found = search_by_symptom(methods, query)
    if not found:
        print("Уверенных вариантов не нашёл. Попробуй короче: «троит», "
              "«нет тяги», «разряжается», «нет READY», «пневма падает».")
        return
    print("\nВарианты по жалобе, сверху самые похожие:")
    for item in found:
        print(f"  {item['score']:>3}  {item['method'].title}")
    method = pick_method([item["method"] for item in found],
                         title="Открыть методику?")
    if method:
        method_action(method, "Тип авто не указан", query, complaint=query, state=state)


def oscillogram_menu():
    items = list_oscillograms()
    idx = ask_choice("ASCII-осциллограмма в терминале:",
                     [title for _, title in items],
                     hint="это форма сигнала символами; точные вольты и "
                          "миллисекунды всё равно записывай цифрами")
    if idx is None:
        return
    print()
    print(render_oscillogram(items[idx][0]))
    input("\nEnter — в меню: ")


def calculator_menu():
    idx = ask_choice(
        "Калькулятор:",
        ["Падение напряжения на проводе или плохой массе",
         "Утечка тока и на сколько хватит аккумулятора"],
        hint="калькулятор считает по цифрам, но не заменяет измерение "
             "под нагрузкой")
    if idx is None:
        return
    try:
        if idx == 0:
            current = ask_float("Ток нагрузки, ампер", "40")
            if current is None:
                return
            mode = ask_choice(
                "Как задаём цепь?",
                ["По длине и сечению провода",
                 "По измеренному сопротивлению цепи"])
            if mode is None:
                return
            if mode == 0:
                length = ask_float("Длина провода в одну сторону, метров",
                                   "2,5")
                section = ask_float("Сечение провода, мм²", "16")
                voltage = ask_float("Напряжение системы, вольт", "12",
                                    default=12)
                if None in (length, section, voltage):
                    return
                result = voltage_drop(current, length_m=length,
                                      cross_section_mm2=section,
                                      system_voltage=voltage)
            else:
                resistance = ask_float("Сопротивление цепи, ом", "0,02")
                voltage = ask_float("Напряжение системы, вольт", "12",
                                    default=12)
                if None in (resistance, voltage):
                    return
                result = voltage_drop(current, resistance_ohm=resistance,
                                      system_voltage=voltage)
            print()
            print(render_voltage_drop(result))
        else:
            current_ma = ask_float("Утечка тока после засыпания, миллиампер",
                                   "85")
            battery = ask_float("Ёмкость аккумулятора, А·ч", "60", default=60)
            if None in (current_ma, battery):
                return
            print()
            print(render_parasitic_draw(parasitic_draw(current_ma, battery)))
    except ValueError as exc:
        print(f"Не смог посчитать: {exc}. Проверь цифры и попробуй ещё раз.")
    input("\nEnter — в меню: ")


def journal_menu():
    journal = RepairJournal()
    idx = ask_choice(
        "Журнал ремонтов:",
        ["Показать последние записи",
         "Найти по машине, жалобе, детали или выводу",
         "Где лежат журнал и протоколы"],
        hint="журнал пополняется сам после каждого чек-листа")
    if idx is None:
        return
    if idx == 0:
        entries = journal.entries()[-20:]
        print()
        print(journal.render(entries))
    elif idx == 1:
        query = ask_text("Что ищем в журнале", "Astra, VP44, масса, реле")
        if query:
            print()
            print(journal.render(journal.search(query)))
    else:
        print(f"\nСводка журнала: {journal.summary_path}")
        print(f"Индекс для поиска: {journal.index_path}")
        print(f"Протоколы: {journal.protocols_dir}")
    input("\nEnter — в меню: ")


def tariff_menu(state):
    print()
    print(render_tariff(state))
    idx = ask_choice(
        "Тариф и своя машина:",
        ["Выбрать/сменить свою машину (раз в 30 дней)",
         "Список марок",
         "Принять коммерческую лицензию: все машины, 1% от дохода",
         "Расчёт полной версии для СТО"],
        hint="дома бесплатно одна своя машина без лимита неисправностей, зарабатываешь — коммерческий режим")
    if idx == 0:
        brand = ask_text("Марка своей машины", "Opel")
        if brand:
            model = ask_text("Модель", "Astra G") or ""
            year = ask_text("Год", "1999") or ""
            vin = ask_text("VIN, необязательно, хранится только хеш локально") or ""
            try:
                choose_car(state, brand, model, year, vin)
                save_state(state)
                print(f"Своя машина: {car_title(state)}")
            except ValueError as exc:
                print(exc)
    elif idx == 1:
        print(", ".join(BRANDS))
    elif idx == 2:
        print("Коммерческое использование: все машины, платёж 1% от дохода")
        print("от работ с программой, отчёт и оплата ежеквартально.")
        print("Полные условия: COMMERCIAL-LICENSE.")
        confirm = ask_text("Напиши ПРИНИМАЮ, чтобы включить коммерческий режим")
        if confirm and confirm.strip().upper() == "ПРИНИМАЮ":
            accept_commercial(state)
            save_state(state)
            print("Коммерческий режим включён, все машины открыты.")
            print("Перезапусти программу, чтобы список методик обновился.")
        else:
            print("Не включил. Домашний режим остался как был.")
    elif idx == 3:
        income = ask_float("Доход СТО за месяц от работ с программой, BYN",
                           "10000")
        places = ask_float("Рабочих мест", "1", default=1)
        if income is not None and places is not None:
            try:
                r = sto_payment(income, int(places))
                print(f"Подписка: {r['subscription_byn']:g} BYN, "
                      f"1% от дохода: {r['percent_byn']:g} BYN, "
                      f"потолок: {r['cap_byn']:g} BYN")
                print(f"Итого за месяц: {r['payment_byn']:g} BYN")
            except ValueError as exc:
                print(exc)
    input("\nEnter — в меню: ")


def print_help():
    print("""avto-diagnost — диагностика авто по шагам, протоколам и журналу.

Запуск без команд открывает дружелюбное меню по-русски.

Команды:
  avdiag                         меню
  avdiag list                    список всех методик
  avdiag search MAP              поиск словом по методикам
  avdiag symptom не заводится    поиск по жалобе свободными словами
  avdiag osc                     список ASCII-осциллограмм
  avdiag osc holl                показать осциллограмму датчика Холла
  avdiag calc-drop 40 2.5 16     падение: ток А, длина м, сечение мм²
  avdiag calc-leak 85 60         утечка: мА и ёмкость батареи А·ч
  avdiag journal                 последние записи журнала ремонтов
  avdiag journal Astra           поиск по журналу
  avdiag buycheck                проверка перед покупкой машины
  avdiag tariff                  тариф: дома одна своя машина, коммерчески все
  avdiag brands                  список марок
  avdiag car Opel Astra 1999     своя машина дома (смена раз в 30 дней)
  avdiag commercial accept       принять коммерческую лицензию, все машины
  avdiag report 10000            одна форма квартального отчёта, доход BYN
  avdiag sto 10000 1             расчёт полной версии СТО: доход BYN, мест
  avdiag license                 условия: личное бесплатно, коммерческое 1%
  avdiag help                    эта подсказка
""")


def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    catalog = load_catalog()
    state = load_state()
    methods = visible_methods(list_methods(catalog), state)
    if argv:
        command = argv[0].lower()
        if command in ("help", "--help", "-h", "помощь"):
            print_help()
            return 0
        if command == "list":
            for m in methods:
                print(f"{m.filename}: {m.title}" + (" [HV]" if m.hv else ""))
            return 0
        if command == "search" and len(argv) > 1:
            found = search_methods(methods, " ".join(argv[1:]))
            if not found:
                print("Ничего не нашёл. Попробуй другое слово или поиск "
                      "жалобой: avdiag symptom троит на холодную")
            for m in found:
                print(f"{m.filename}: {m.title}")
            return 0
        if command in ("symptom", "жалоба") and len(argv) > 1:
            query = " ".join(argv[1:])
            found = search_by_symptom(methods, query)
            if not found:
                print("По жалобе уверенных вариантов не нашёл. "
                      "Попробуй короче или открой меню: avdiag")
            for item in found:
                print(f"{item['score']:>3}  {item['method'].filename}: "
                      f"{item['method'].title}")
            return 0
        if command in ("osc", "осциллограмма"):
            if len(argv) == 1:
                for key, title in list_oscillograms():
                    print(f"{key}: {title}")
            else:
                print(render_oscillogram(argv[1]))
            return 0
        if command == "calc-drop":
            try:
                current, length, section = [float(x.replace(",", "."))
                                            for x in argv[1:4]]
                print(render_voltage_drop(voltage_drop(
                    current, length_m=length, cross_section_mm2=section)))
            except (ValueError, IndexError):
                print("Нужно три числа: ток, длина и сечение. "
                      "Пример: avdiag calc-drop 40 2.5 16")
                return 2
            return 0
        if command == "calc-leak":
            try:
                current_ma = float(argv[1].replace(",", "."))
                battery = (float(argv[2].replace(",", "."))
                           if len(argv) > 2 else 60.0)
                print(render_parasitic_draw(
                    parasitic_draw(current_ma, battery)))
            except (ValueError, IndexError):
                print("Нужно число утечки в мА и, если хочешь, ёмкость "
                      "батареи. Пример: avdiag calc-leak 85 60")
                return 2
            return 0
        if command in ("journal", "журнал"):
            journal = RepairJournal()
            if len(argv) > 1:
                print(journal.render(journal.search(" ".join(argv[1:]))))
            else:
                print(journal.render(journal.entries()[-20:]))
            return 0
        if command in ("tariff", "тариф"):
            print(render_tariff(state))
            return 0
        if command in ("brands", "марки"):
            print(", ".join(BRANDS))
            return 0
        if command in ("car", "машина", "brand", "марка") and len(argv) > 1:
            try:
                brand, model, year, vin = parse_car_args(argv[1:])
                choose_car(state, brand, model, year, vin)
                save_state(state)
                print(f"Своя машина: {car_title(state)}")
                print("Неисправности по ней дома без лимита.")
                return 0
            except ValueError as exc:
                print(exc)
                return 2
        if command in ("report", "отчёт", "отчет") and len(argv) > 1:
            try:
                print(quarterly_report(float(argv[1].replace(",", ".")),
                                       period=" ".join(argv[2:])))
                return 0
            except ValueError as exc:
                print(exc)
                return 2
        if command in ("commercial", "коммерческий"):
            if len(argv) > 1 and argv[1].lower() in ("accept", "принимаю"):
                accept_commercial(state)
                save_state(state)
                print("Коммерческий режим включён, все машины открыты.")
                print("Платёж 1% от дохода, отчёт ежеквартально: "
                      "COMMERCIAL-LICENSE.")
                return 0
            print(render_tariff(state))
            print("Включить: avdiag commercial accept")
            return 0
        if command in ("sto", "сто"):
            try:
                income = float(argv[1].replace(",", "."))
                places = int(argv[2]) if len(argv) > 2 else 1
                r = sto_payment(income, places)
            except (ValueError, IndexError):
                print("Нужно: доход за месяц BYN и число рабочих мест. "
                      "Пример: avdiag sto 10000 1")
                return 2
            print("Полная версия для СТО: ИИ-бот, подписчики, статистика,")
            print("обновления, контроль. Обычным людям не нужна.")
            print(f"Доход: {r['income_byn']:g} BYN, мест: {r['workplaces']}")
            print(f"Подписка: {r['subscription_byn']:g} BYN "
                  f"(120 первое место, 90 следующее)")
            print(f"1% от дохода: {r['percent_byn']:g} BYN, "
                  f"потолок: {r['cap_byn']:g} BYN")
            print(f"Итого за месяц: {r['payment_byn']:g} BYN "
                  "(первый год просто подписка, процент только при доходе выше 50000)")
            return 0
        if command in ("license", "лицензия"):
            print("Дома бесплатно одна своя машина, смена раз в 30 дней,")
            print("неисправности по ней без лимита: семья, учёба, помощь без дохода.")
            print("Коммерческое использование без ИИ — все машины по коммерческой")
            print("лицензии: 1% от дохода от использования программы, отчёт и")
            print("оплата ежеквартально. Полные условия: LICENSE и")
            print("COMMERCIAL-LICENSE. Твой тариф: avdiag tariff")
            print("Дополнительные функции коммерческой версии (ИИ-бот по шагам,")
            print("подписчики и учёт, языки, статистика, обновления) описаны")
            print("в README, раздел «Коммерческое использование».")
            return 0
        if command in ("buycheck", "покупка"):
            method = [m for m in methods
                      if m.filename == "proverka-pered-pokupkoy.md"]
            if method:
                car = ask_text("Какая машина перед покупкой",
                               "Passat B8 2016 2.0 TDI") or ""
                run_checklist(method[0], "Проверка перед покупкой",
                              "Проверка перед покупкой машины", car=car,
                              complaint="осмотр перед покупкой", state=state)
            return 0
        print(f"Не понял команду «{argv[0]}». Вот что умею:")
        print_help()
        return 2

    print("avto-diagnost — диагностика авто по шагам и чек-листам")
    print("Сначала понять и записать, потом отключать и разбирать.")
    print("В любом меню 0 или «назад» возвращает назад, Ctrl+C останавливает "
          "программу.")
    while True:
        idx = ask_choice(
            "Главное меню:",
            ["Диагностика машины по жалобе и чек-листу",
             "Поиск по симптому свободными словами",
             "Все методики списком",
             "Поиск по методикам одним словом",
             "Журнал ремонтов и протоколы",
             "ASCII-осциллограммы в терминале",
             "Калькуляторы: падение напряжения и утечка тока",
             "Проверка перед покупкой машины",
             "HV-безопасность гибрид/электро",
             "Тариф и своя машина: дома одна, коммерчески все"],
            hint="если машина уже перед тобой, выбирай первый пункт", footer="Идея: Геннадий Веренич · Реализация: Muse")
        if idx is None:
            print("Пока. Протоколы и журнал сохранены в домашней папке.")
            return 0
        if idx == 0:
            diagnose(catalog, methods, state=state)
        elif idx == 1:
            symptom_search_menu(methods, state=state)
        elif idx == 2:
            method = pick_method(methods, title="Все методики:")
            if method:
                method_action(method, "Тип авто не указан", "Общая проверка", state=state)
        elif idx == 3:
            query = ask_text("Слово для поиска", "MAP, CAN, VP44, утечка")
            if query:
                method = pick_method(search_methods(methods, query),
                                     title="Нашёл по слову:")
                if method:
                    method_action(method, "Тип авто не указан", query,
                                  complaint=query, state=state)
        elif idx == 4:
            journal_menu()
        elif idx == 5:
            oscillogram_menu()
        elif idx == 6:
            calculator_menu()
        elif idx == 7:
            method = [m for m in methods
                      if m.filename == "proverka-pered-pokupkoy.md"]
            if method:
                car = ask_text("Какая машина перед покупкой",
                               "Octavia A7 2015 1.6 TDI") or ""
                run_checklist(method[0], "Проверка перед покупкой",
                              "Проверка перед покупкой машины", car=car,
                              complaint="осмотр перед покупкой", state=state)
        elif idx == 9:
            tariff_menu(state)
            methods = visible_methods(list_methods(catalog), state)
        elif idx == 8:
            hv = [m for m in methods if m.filename == "hv-bezopasnost.md"]
            if hv:
                show_method(hv[0], state=state)
            else:
                print("Методику HV-безопасности не нашёл в папке methods/. "
                      "Проверь, что программа распакована полностью.")


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyboardInterrupt, EOFError):
        print("\nОстановлено. Уже сохранённые протоколы и журнал не потеряны.")
