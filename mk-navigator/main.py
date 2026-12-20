#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""mk-navigator — навигатор проектирования и отладки профессиональных
устройств на STM32/ESP32. Терминальное меню по-русски, чистый Python.

Логика как у avto-diagnost: задача/симптом -> методика -> чек-лист ->
протокол и журнал. Плюс мастер выбора архитектуры, поиск по базе знаний
(SQLite FTS5: учебник G474 + методики + твои мануалы), калькуляторы и
импорт документации. Программа не фантазирует: где нет данных, честно
говорит need_info / need_manual.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mknav import core, db

EXIT_WORDS = {"0", "выход", "назад", "q", "quit", "exit"}


def ask_choice(title, options, hint="", footer=""):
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


def ask_float(prompt, example=""):
    while True:
        raw = ask_text(prompt, example)
        if raw is None or raw == "":
            return None
        try:
            return float(raw.replace(",", "."))
        except ValueError:
            print(f"Не понял число «{raw}». Пиши цифрами, можно с запятой.")


def show_method(method):
    print(f"\n=== {method.title} ===")
    print(f"Раздел: {method.section}. Платформы: "
          f"{', '.join(method.platforms) or 'обе'}.")
    for title, body in method.sections_text():
        print(f"\n## {title}\n")
        print(body)
        raw = input("\nEnter — следующий раздел, «назад» — в меню: ")
        if raw.strip().lower() in EXIT_WORDS:
            return


def run_checklist(method):
    steps = method.checklist()
    if not steps:
        print("В этой методике нет чек-листа, покажу её целиком.")
        show_method(method)
        return
    print(f"\n=== Чек-лист: {method.title} ===")
    print("Идём по порядку, не прыгаем. Нет инструмента или данных — "
          "честно «Пропустить»: пропуск лучше выдуманной цифры.")
    proto = core.Protocol("чек-лист", method.title)
    for i, step in enumerate(steps, 1):
        print(f"\nШаг {i} из {len(steps)}: {step}")
        idx = ask_choice("Что получилось?",
                         ["Норма — цифра/признак в пределах методики",
                          "Отклонение — не в норме",
                          "Пропустить — нет инструмента, данных или условий"])
        if idx is None:
            print("Остановились досрочно, записанное сохраняю.")
            break
        result = ["норма", "отклонение", "пропущено"][idx]
        note = ask_text("Заметка: цифры, условия, что видел",
                        "3,28 В под нагрузкой, пульсации 40 мВ")
        proto.add(step, result, note or "")
        if result == "отклонение":
            print("Отклонение записано. Дальше — ветвление методики, "
                  "а не замена деталей по списку.")
            idx2 = ask_choice("Продолжить или чинить найденное?",
                              ["Продолжить чек-лист",
                               "Остановиться и чинить причину"])
            if idx2 != 0:
                break
    print()
    print(proto.render())
    proto.save()
    print(f"\nПротокол записан в журнал: {core.JOURNAL_PATH}")


def method_menu(method):
    while True:
        idx = ask_choice(f"Методика: {method.title}",
                         ["Читать целиком по разделам",
                          "Пройти чек-лист с протоколом"])
        if idx is None:
            return
        if idx == 0:
            show_method(method)
        else:
            run_checklist(method)


def browse_methods(methods):
    while True:
        groups = core.methods_by_section(methods)
        idx = ask_choice("Разделы навигатора",
                         [f"{s} ({len(ms)})" for s, ms in groups])
        if idx is None:
            return
        section, ms = groups[idx]
        while True:
            j = ask_choice(f"Раздел: {section}", [m.title for m in ms])
            if j is None:
                break
            method_menu(ms[j])


def search_menu(methods):
    q = ask_text("Опиши задачу или симптом своими словами",
                 "зависает i2c, греется стабилизатор, пид раскачивается")
    if not q:
        return
    hits = core.search_methods(methods, q)
    if not hits:
        print("По методикам пусто. Попробуй поиск по базе знаний (пункт "
              "меню) или другие слова: название интерфейса, узла, симптома.")
        return
    while True:
        idx = ask_choice("Подходящие методики",
                         [f"{m.title} [{m.section}]" for _, m in hits])
        if idx is None:
            return
        method_menu(hits[idx][1])


# ------------------------------------------------------------------ мастер
WIZARD_UI = [
    ("radio", "Нужно радио в самом устройстве?",
     [("wifi", "Wi-Fi"), ("ble", "Только BLE"),
      ("both", "Wi-Fi и BLE"), ("none", "Радио не нужно")]),
    ("determinism", "Жёсткие сроки реакции?",
     [("hard", "Да: двигатель, защита, захват точнее ~10 мкс"),
      ("soft", "Мягкие: миллисекунды терпимы"),
      ("none", "Нет: секунды не важны")]),
    ("analog", "Аналоговая часть?",
     [("precise", "Точная: малые сигналы, точность важнее цены"),
      ("ordinary", "Обычная: датчики, делители, NTC"),
      ("none", "Аналога нет, только цифра")]),
    ("power", "Питание?",
     [("battery_years", "Батарея на годы"),
      ("battery_months", "Батарея/аккумулятор на недели-месяцы"),
      ("mains", "Сеть/блок питания"),
      ("auto", "Автомобильная сеть 12/24 В")]),
    ("interfaces", "Главный внешний интерфейс?",
     [("can", "CAN"), ("rs485", "RS485/Modbus"),
      ("uart_i2c_spi", "UART/I2C/SPI"),
      ("usb", "USB"), ("ethernet", "Ethernet"),
      ("mixed", "Смешанно, всего понемногу")]),
    ("environment", "Среда работы?",
     [("auto", "Автомобиль"), ("industrial", "Производство/цех"),
      ("home", "Дом/лаборатория"), ("outdoor", "Улица/поле")]),
    ("complexity", "Сложность логики?",
     [("simple", "Простая: несколько состояний"),
      ("medium", "Средняя: подсистемы, протоколы, меню"),
      ("complex", "Сложная: сеть, файлы, несколько потоков")]),
    ("update", "Обновление прошивки после установки?",
     [("ota", "По воздуху/сети (OTA)"),
      ("wired", "По проводу при обслуживании"),
      ("none", "Не обновляется")]),
    ("safety", "Цена отказа?",
     [("danger", "Опасность людям/имуществу"),
      ("money", "Деньги: простой, брак, потери"),
      ("comfort", "Комфорт: неудобно, но не страшно")]),
]


def wizard(methods):
    print("\n=== Мастер нового проекта ===")
    print("Отвечай честно: мастер не угадывает, а считает по твоим "
          "ответам. Чего не знает — помечает need_info/need_manual.")
    name = ask_text("Название устройства/проекта", "контроллер насоса")
    if name is None:
        return
    answers = {}
    for key, question, options in WIZARD_UI:
        idx = ask_choice(question, [label for _, label in options])
        if idx is None:
            print("Мастер отменён, ничего не записал.")
            return
        answers[key] = options[idx][0]
    res = core.decide_architecture(answers)
    proto = core.Protocol("мастер проекта", name or "без названия")
    print("\n=== Результат мастера ===")
    print(f"\nПлатформа: {res['platform']}")
    proto.add("Платформа", "решение", res["platform"])
    print("\nПочему:")
    for r in res["reasons"]:
        print(f"  - {r}")
        proto.add("Обоснование", "норма", r)
    print(f"\nСтруктура программы: {res['structure']}")
    proto.add("Структура программы", "решение", res["structure"])
    for n in res["need_info"] + res["need_manual"]:
        print(f"\n{n}")
        proto.add("Не хватает данных", "пропущено", n)
    by_id = {m.id: m for m in methods}
    nxt = [by_id[i] for i in res["next_methods"] if i in by_id]
    print("\nСледующие методики по порядку:")
    for i, m in enumerate(nxt, 1):
        print(f"  {i}. {m.title}")
        proto.add(f"Методика: {m.title}", "план", m.section)
    proto.save()
    print(f"\nПлан записан в журнал: {core.JOURNAL_PATH}")
    while nxt:
        idx = ask_choice("Открыть методику из плана?",
                         [m.title for m in nxt])
        if idx is None:
            return
        method_menu(nxt[idx])


# -------------------------------------------------------------------- база
def ensure_db():
    conn = db.connect()
    st = db.stats(conn)
    if st["chunks"] == 0:
        print("База знаний пуста, собираю из учебника и методик...")
        db.build_base(conn)
    return conn


def db_search_menu():
    conn = ensure_db()
    st = db.stats(conn)
    print(f"\nБаза: источников {st['sources']}, фрагментов {st['chunks']} "
          f"({st['by_kind']}).")
    q = ask_text("Запрос по базе", "dead time таймер, anti-windup, bus-off")
    if not q:
        conn.close()
        return
    hits = db.search(conn, q)
    conn.close()
    if not hits:
        print("need_manual: в базе по этому запросу пусто. Это не значит, "
              "что ответа нет в природе, — значит, его нет в загруженных "
              "документах. Добавь мануал (пункт «Добавить документацию») "
              "или переформулируй запрос.")
        return
    for i, h in enumerate(hits, 1):
        page = f", стр. {h['page']}" if h["page"] else ""
        print(f"\n{i}. [{h['kind']}] {h['title']}{page}")
        if h["heading"]:
            print(f"   Раздел: {h['heading']}")
        print(f"   {h['snip']}")
        print(f"   Источник: {h['path']}")


def import_menu():
    print("\n=== Добавить документацию в базу ===")
    print("PDF (нужен pdftotext), .txt, .md. Файл или папка целиком. "
          "Дубли по хэшу пропускаются, новая ревизия того же файла "
          "заменяет старую.")
    path = ask_text("Путь к файлу или папке", "~/docs/RM0440.pdf")
    if not path:
        return
    path = os.path.expanduser(path)
    vendor = ask_text("Производитель (необязательно)", "ST, Espressif") or ""
    doc = ask_text("Номер документа (необязательно)", "RM0440") or ""
    rev = ask_text("Ревизия (необязательно)", "9") or ""
    conn = ensure_db()
    try:
        files = db.iter_files([path])
    except ImportError as e:
        print(e)
        conn.close()
        return
    if not files:
        print("Файлов не найдено (PDF/.txt/.md).")
        conn.close()
        return
    meta = {"vendor": vendor, "doc_id": doc, "revision": rev}
    if len(files) > 1 and (doc or rev):
        print("ВНИМАНИЕ: номер/ревизия для папки игнорируются, "
              "импортируй по одному для точных метаданных.")
        meta.update(doc_id="", revision="")
    for f in files:
        try:
            r = db.import_file(conn, f, kind="manual", meta=meta,
                               replace=True)
            print(f"{r['status']}: {os.path.basename(f)} — "
                  f"фрагментов {r['chunks']}"
                  + (f", страниц {r['pages']}" if r["pages"] else ""))
        except ImportError as e:
            print(f"ОШИБКА: {e}")
    conn.close()


# ------------------------------------------------------------- калькуляторы
def calculators():
    while True:
        idx = ask_choice("Калькуляторы", [
            "Делитель напряжения (прямой и обратный)",
            "Ошибка скорости UART",
            "Размер кольцевого буфера",
            "Срок жизни от батареи",
            "PID по Ziegler-Nichols (стартовая точка)",
            "Сопротивление NTC по напряжению делителя",
            "Оценка стека",
        ])
        if idx is None:
            return
        try:
            if idx == 0:
                vin = ask_float("Vin, В", "24")
                r1 = ask_float("R1 сверху, Ом", "47000")
                r2 = ask_float("R2 к земле, Ом", "10000")
                if None in (vin, r1, r2):
                    continue
                vout, ma = core.voltage_divider(vin, r1, r2)
                print(f"Vout = {vout:.3f} В, ток делителя {ma:.3f} мА. "
                      "Проверь: Vout при максимальном Vin не выше "
                      "питания МК + 0,3 В, а импеданс делителя не "
                      "мешает ADC (время выборки!).")
            elif idx == 1:
                fck = ask_float("Частота шины периферии, Гц", "170000000")
                baud = ask_float("Скорость, бод", "115200")
                if None in (fck, baud):
                    continue
                actual, err = core.baud_error(fck, baud)
                verdict = "норма" if abs(err) < 1 else \
                    ("граница" if abs(err) < 2 else "СТОП, слишком много")
                print(f"Фактически {actual:.0f} бод, ошибка {err:+.2f}% — "
                      f"{verdict}. Суммарно с партнёром держи < 2%.")
            elif idx == 2:
                bps = ask_float("Поток, байт/с", "11520 для UART 115200")
                lat = ask_float("Худшая задержка обработки, мс", "50")
                if None in (bps, lat):
                    continue
                size = core.ring_buffer_size(bps, lat)
                print(f"Буфер {size} байт (поток x задержка x запас 2, "
                      "степень двойки). Переполнение должно считаться "
                      "счётчиком, а не молчать.")
            elif idx == 3:
                cap = ask_float("Ёмкость батареи, мА*ч", "2400")
                sleep = ask_float("Ток сна, мкА", "5")
                wake = ask_float("Ток бодрствования, мА", "40")
                wms = ask_float("Время бодрствования, мс", "200")
                per = ask_float("Период пробуждений, с", "300")
                if None in (cap, sleep, wake, wms, per):
                    continue
                avg = core.avg_current(sleep, wake, wms, per)
                days = core.battery_life_days(cap, avg)
                print(f"Средний ток {avg*1000:.1f} мкА, срок {days:.0f} "
                      f"дней ({days/365:.1f} года). Саморазряд и холод "
                      "съедят ещё 20-40%, закладывай честно.")
            elif idx == 4:
                ku = ask_float("Ku — усиление на границе колебаний", "8")
                tu = ask_float("Tu — период колебаний, с", "12")
                if None in (ku, tu):
                    continue
                for name, (kp, ti, td) in core.pid_ziegler_nichols(
                        ku, tu).items():
                    s = f"{name}: Kp={kp:.3g}"
                    if ti:
                        s += f", Ti={ti:.3g} с (Ki=Kp/Ti={kp/ti:.3g})"
                    if td:
                        s += f", Td={td:.3g} с (Kd=Kp*Td={kp*td:.3g})"
                    print(s)
                print("Это агрессивная стартовая точка. Начинай с Kp в "
                      "2-3 раза меньше и доводи по переходной "
                      "характеристике, методика pid-naladka.")
            elif idx == 5:
                rf = ask_float("R фиксированный сверху, Ом", "10000")
                vcc = ask_float("Vcc делителя, В", "3.3")
                vadc = ask_float("Напряжение на NTC, В", "1.65")
                if None in (rf, vcc, vadc):
                    continue
                r = core.ntc_resistance(rf, vcc, vadc)
                print(f"R_NTC = {r:.0f} Ом. Температуру бери по таблице "
                      "производителя конкретного NTC или формуле "
                      "Стейнхарта с его коэффициентами (need_manual: "
                      "datasheet датчика).")
            elif idx == 6:
                local = ask_float("Локальные переменные глубокого вызова, "
                                  "байт", "256")
                depth = ask_float("Глубина вложенности вызовов", "6")
                if None in (local, depth):
                    continue
                est = core.stack_estimate(local, int(depth))
                print(f"Оценка стека ~{est} байт с запасом 1,5. Проверяй "
                      "измерением: заполни стек паттерном 0xA5 и посмотри "
                      "водяной знак после худшего сценария.")
        except ValueError as e:
            print(f"СТОП: {e}")


def journal_menu():
    recs = core.read_journal()
    if not recs:
        print("Журнал пуст. Пройди чек-лист или мастера — записи появятся.")
        return
    for r in recs:
        bad = sum(1 for s in r["steps"] if s["result"] == "отклонение")
        print(f"{r['started']}  [{r['kind']}] {r['title']} — "
              f"шагов {len(r['steps'])}, отклонений {bad}")


def coverage_menu(methods):
    print("\n=== Матрица покрытия и честные границы ===")
    for section, ms in core.methods_by_section(methods):
        print(f"\n{section}: методик {len(ms)}")
        for m in ms:
            print(f"  - {m.title} (чек-лист: {len(m.checklist())} шагов)")
    conn = ensure_db()
    st = db.stats(conn)
    conn.close()
    print(f"\nБаза знаний: источников {st['sources']}, фрагментов "
          f"{st['chunks']}, по видам {st['by_kind']}.")
    print("""
ЧЕСТНЫЕ ГРАНИЦЫ. «Все проблемы закрыты» буквально недостижимо:
- Точные регистры, тайминги и электрические нормы конкретного чипа —
  только reference manual и datasheet твоей ревизии (need_manual).
  Навигатор говорит, где смотреть и что считать, а не заменяет мануал.
- Errata конкретного кремния навигатор не знает, пока ты не добавишь
  errata в базу. Добавляй при выборе чипа, до разводки платы.
- Сертификация (EMC, безопасность, радио) — лаборатории и нормы страны,
  здесь только подготовка к ним.
- Силовые и высоковольтные расчёты (инверторы, изоляция) требуют
  проверки измерением и запаса; методика даёт порядок, не гарантию.
- Код после ИИ навигатор учит проверять, но не проверяет за тебя:
  тесты и стенд остаются твоими.
Где данных не хватает, программа спрашивает (need_info) или требует
документ (need_manual), а не выдумывает цифру.""")


def main():
    methods = core.list_methods()
    print("mk-navigator — проектирование и отладка устройств на "
          "STM32/ESP32.")
    print(f"Методик: {len(methods)}. HAL/LL/регистры и ESP-IDF, "
          "без Arduino. Логика состояниями.")
    while True:
        idx = ask_choice("Главное меню", [
            "Новый проект: мастер выбора архитектуры и плана",
            "Методики по разделам",
            "Поиск методики по задаче/симптому",
            "Поиск по базе знаний (учебник + мануалы)",
            "Добавить документацию в базу",
            "Калькуляторы",
            "Журнал протоколов",
            "Матрица покрытия и честные границы",
        ], hint="0 — выход", footer="Идея: Геннадий Веренич · Реализация: Muse")
        if idx is None:
            print("До связи. Устройство, от которого зависит моя "
                  "работоспособность, делай с запасом.")
            return
        [lambda: wizard(methods),
         lambda: browse_methods(methods),
         lambda: search_menu(methods),
         db_search_menu,
         import_menu,
         calculators,
         journal_menu,
         lambda: coverage_menu(methods)][idx]()


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nВыход.")
