# -*- coding: utf-8 -*-
"""Ядро mk-navigator: каталог методик, поиск, чек-листы, протокол,
мастер выбора архитектуры, калькуляторы. Чистый Python, без зависимостей."""
import os
import re
import json
import datetime

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
METHODS_DIR = os.path.join(BASE, "methods")
DATA_DIR = os.path.join(BASE, "data")
JOURNAL_PATH = os.path.join(DATA_DIR, "journal.jsonl")

SECTIONS = [
    "Постановка задачи",
    "Архитектура и выбор МК",
    "Железо: питание, защита, плата",
    "Структура программы",
    "Периферия и протоколы",
    "Связь и интерфейс с ПК",
    "ТАУ и алгоритмы",
    "Надёжность",
    "Отладка и приёмка",
]

META_RE = re.compile(r"<!--\s*id:\s*([^;]+);\s*section:\s*([^;]+);"
                     r"\s*tags:\s*([^;]+);\s*platforms:\s*([^-]+)-->")
CHECK_RE = re.compile(r"^- \[[ xX]\]\s*(.+)$", re.M)


class Method:
    def __init__(self, path, meta, title):
        self.path = path
        self.id = meta.get("id", os.path.splitext(os.path.basename(path))[0])
        self.section = meta.get("section", "Прочее")
        self.tags = [t.strip().lower() for t in meta.get("tags", "").split(",")
                     if t.strip()]
        self.platforms = [p.strip() for p in meta.get("platforms", "").split(",")
                          if p.strip()]
        self.title = title or self.id
        self._text = None

    def text(self):
        if self._text is None:
            with open(self.path, encoding="utf-8") as f:
                self._text = f.read()
        return self._text

    def checklist(self):
        return [m.strip() for m in CHECK_RE.findall(self.text())]

    def sections_text(self):
        """[(заголовок, тело)] по ## заголовкам."""
        out, cur, buf = [], None, []
        for line in self.text().splitlines():
            if line.startswith("## "):
                if cur is not None:
                    out.append((cur, "\n".join(buf).strip()))
                cur, buf = line[3:].strip(), []
            elif cur is not None:
                buf.append(line)
        if cur is not None:
            out.append((cur, "\n".join(buf).strip()))
        return out


def list_methods(methods_dir=METHODS_DIR):
    methods = []
    if not os.path.isdir(methods_dir):
        return methods
    for name in sorted(os.listdir(methods_dir)):
        if not name.endswith(".md"):
            continue
        path = os.path.join(methods_dir, name)
        with open(path, encoding="utf-8") as f:
            head = f.read(4000)
        m = META_RE.search(head)
        meta = {}
        if m:
            meta = {"id": m.group(1).strip(), "section": m.group(2).strip(),
                    "tags": m.group(3).strip(),
                    "platforms": m.group(4).strip()}
        title = ""
        for line in head.splitlines():
            if line.startswith("# "):
                title = line[2:].strip()
                break
        methods.append(Method(path, meta, title))
    order = {s: i for i, s in enumerate(SECTIONS)}
    methods.sort(key=lambda x: (order.get(x.section, 99), x.title))
    return methods


def methods_by_section(methods):
    out = {}
    for m in methods:
        out.setdefault(m.section, []).append(m)
    return [(s, out[s]) for s in SECTIONS if s in out] + \
           [(s, out[s]) for s in out if s not in SECTIONS]


def _words(query):
    return [w for w in re.split(r"[^\w\-]+", query.lower(), flags=re.U)
            if len(w) > 2]


def search_methods(methods, query, limit=12):
    """Поиск по тегам, заголовку и тексту. Возвращает [(балл, Method)]."""
    words = _words(query)
    if not words:
        return []
    scored = []
    for m in methods:
        score = 0
        title_l = m.title.lower()
        text_l = None
        for w in words:
            if any(w in t or t in w for t in m.tags):
                score += 5
            if w in title_l:
                score += 4
            if w in m.id:
                score += 3
        if score == 0:
            text_l = m.text().lower()
            for w in words:
                score += min(text_l.count(w), 3)
        if score:
            scored.append((score, m))
    scored.sort(key=lambda x: -x[0])
    return scored[:limit]


# ---------------------------------------------------------------- протокол
class Protocol:
    """Протокол прохождения чек-листа или мастера проекта."""

    def __init__(self, kind, title):
        self.kind = kind
        self.title = title
        self.started = datetime.datetime.now().isoformat(timespec="seconds")
        self.steps = []

    def add(self, step, result, note=""):
        self.steps.append({"step": step, "result": result, "note": note})

    def render(self):
        lines = [f"ПРОТОКОЛ: {self.title}", f"Тип: {self.kind}",
                 f"Начало: {self.started}", ""]
        for i, s in enumerate(self.steps, 1):
            lines.append(f"{i}. [{s['result']}] {s['step']}")
            if s["note"]:
                lines.append(f"   Заметка: {s['note']}")
        bad = [s for s in self.steps if s["result"] == "отклонение"]
        skip = [s for s in self.steps if s["result"] == "пропущено"]
        lines += ["", f"Итого шагов: {len(self.steps)}, отклонений: "
                  f"{len(bad)}, пропущено: {len(skip)}."]
        if bad:
            lines.append("Отклонения — чинить причину, а не следствие, "
                         "и повторить чек-лист с этого шага.")
        if skip:
            lines.append("Пропуски — это need_info: без этих данных вывод "
                         "не доказан, а предположен.")
        return "\n".join(lines)

    def save(self, journal_path=JOURNAL_PATH):
        os.makedirs(os.path.dirname(journal_path), exist_ok=True)
        rec = {"kind": self.kind, "title": self.title,
               "started": self.started, "steps": self.steps,
               "finished": datetime.datetime.now().isoformat(timespec="seconds")}
        with open(journal_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return journal_path


def read_journal(journal_path=JOURNAL_PATH, limit=20):
    if not os.path.exists(journal_path):
        return []
    out = []
    with open(journal_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except ValueError:
                    continue
    return out[-limit:][::-1]


# ------------------------------------------------- мастер выбора архитектуры
# Ответы мастера: ключи и допустимые значения.
WIZARD_QUESTIONS = [
    ("radio", "Нужно радио (Wi-Fi/BLE) в самом устройстве?",
     ["wifi", "ble", "both", "none"]),
    ("determinism", "Есть жёсткие сроки реакции (двигатель, защита, "
     "захват импульсов точнее ~10 мкс)?", ["hard", "soft", "none"]),
    ("analog", "Аналоговая часть: сколько каналов и какая точность?",
     ["precise", "ordinary", "none"]),
    ("power", "Питание и потребление?",
     ["battery_years", "battery_months", "mains", "auto"]),
    ("interfaces", "Главные интерфейсы к внешнему миру?",
     ["can", "rs485", "uart_i2c_spi", "usb", "ethernet", "mixed"]),
    ("environment", "Среда работы?",
     ["auto", "industrial", "home", "outdoor"]),
    ("complexity", "Сложность логики?",
     ["simple", "medium", "complex"]),
    ("update", "Обновление прошивки после установки?",
     ["ota", "wired", "none"]),
    ("safety", "Цена отказа устройства?",
     ["danger", "money", "comfort"]),
]


def decide_architecture(a):
    """a: dict ответов мастера. Возвращает dict: platform, reasons,
    structure, need_info, need_manual, next_methods (id методик)."""
    reasons, need_info, need_manual, nxt = [], [], [], []
    radio = a.get("radio", "none")
    hard = a.get("determinism") == "hard"
    precise = a.get("analog") == "precise"

    if radio in ("wifi", "both") and hard:
        platform = ("Связка: ESP32-S3 (радио, интерфейс, хранение) + "
                    "STM32G4 (быстрая детерминированная часть)")
        reasons.append("Wi-Fi и жёсткие сроки в одном кристалле ESP32 "
                       "конфликтуют: стек Wi-Fi даёт задержки прерываний, "
                       "которые двигатель/защита не прощают.")
        nxt += ["vybor-stm32-esp32", "preryvaniya-prioritety"]
    elif radio in ("wifi", "both", "ble"):
        platform = "ESP32 (S3 — с запасом и USB, C3/C6 — дешевле и меньше)"
        reasons.append("Радио встроено, ESP-IDF даёт стек Wi-Fi/BLE, "
                       "OTA и файловую систему из коробки.")
        nxt += ["vybor-esp32", "wifi-ble-espnow", "interface-pc-telefon",
                "mqtt-mosquitto", "bootloader-ota"]
        if precise:
            reasons.append("Точная аналоговая часть на ESP32 слабая: "
                           "внешний ADC по SPI/I2C или отдельный STM32.")
            nxt.append("adc-dac-datchiki")
    elif hard or precise:
        platform = "STM32 (G4 — моторы/аналог/быстрые таймеры, "
        platform += "F4/H7 — запас производительности, G0/F0 — дёшево)"
        reasons.append("Детерминированные прерывания, сильные таймеры и "
                       "ADC, предсказуемое поведение без радиостека.")
        nxt += ["vybor-semeystva-stm32", "preryvaniya-prioritety", "dma"]
    else:
        platform = ("STM32G0/G4 или ESP32-C3 — решает цена, наличие и "
                    "знакомство; радио не нужно, жёстких сроков нет")
        reasons.append("Задача не требует ни радио, ни жёсткой "
                       "детерминированности: бери то, что есть на складе "
                       "и чем умеешь отлаживать.")
        nxt += ["vybor-stm32-esp32"]

    if a.get("power") == "battery_years":
        reasons.append("Годы от батареи: глубокий сон, потребление "
                       "считается в микроамперах, радио — короткими "
                       "сеансами; STM32L/G0 или ESP32-C3/H2 с дисциплиной сна.")
        need_info.append("need_info: ёмкость батареи, допустимый средний "
                         "ток, частота пробуждений — без цифр срок жизни "
                         "не считается.")
        nxt.append("pitanie")
    if a.get("power") == "auto" or a.get("environment") == "auto":
        reasons.append("Автомобильная сеть: load dump, обратная полярность, "
                       "просадки при стартере — защита питания обязательна, "
                       "не опция.")
        nxt += ["pitanie", "zashita-vhodov-vyhodov"]
    if a.get("interfaces") == "can":
        nxt.append("can")
        need_manual.append("need_manual: datasheet трансивера CAN и "
                           "reference manual МК, раздел FDCAN/BxCAN — "
                           "битрейт и sample point считать по формулам "
                           "оттуда, не по памяти.")
    if a.get("interfaces") == "rs485":
        nxt.append("rs485-modbus")
    if a.get("interfaces") == "ethernet":
        reasons.append("Ethernet: STM32F4/H7 с MAC+PHY или ESP32 с "
                       "внешним PHY; стек LwIP, память под буферы "
                       "закладывать сразу.")
        need_info.append("need_info: нужен ли веб-интерфейс, Modbus TCP, "
                         "скорость 10/100 — от этого объём стека.")
        nxt += ["interface-pc-telefon", "mqtt-mosquitto"]
    if a.get("update") == "ota":
        reasons.append("OTA: два банка/раздела, откат при неудаче, CRC или "
                       "подпись образа; обновление без отката — кирпич "
                       "по расписанию.")
        nxt.append("bootloader-ota")
    if a.get("safety") == "danger":
        reasons.append("Цена отказа — опасность: fail-safe состояния, "
                       "watchdog с окном, независимая аппаратная защита "
                       "там, где софт не успевает.")
        nxt += ["trebovaniya-bezopasnost", "watchdog-brownout-failsafe"]

    cx = a.get("complexity", "medium")
    if cx == "simple":
        structure = ("Без ОС: суперцикл + конечные автоматы + "
                     "неблокирующие таймеры (millis-паттерн). "
                     "Прерывания только фиксируют события.")
        nxt += ["millis-neblokiruyushie", "sostoyaniya-avtomat"]
    elif cx == "medium":
        structure = ("Без ОС или лёгкая кооперативная схема: автоматы по "
                     "подсистемам, кольцевые буферы между ISR и логикой. "
                     "FreeRTOS — только если появились блокирующие "
                     "ожидания нескольких независимых потоков.")
        nxt += ["sostoyaniya-avtomat", "bufery-kolcevye"]
    else:
        structure = ("FreeRTOS: задачи по подсистемам, приоритеты по "
                     "срокам, очереди вместо общих переменных, стек каждой "
                     "задачи измерен, а не угадан.")
        nxt += ["freertos-zadachi", "ocheredi-steki-kucha"]

    need_info.append("need_info: список входов/выходов с уровнями и "
                     "скоростями, бюджет тока, габариты и разъёмы — "
                     "без таблицы пинов выбор корпуса не делается.")
    nxt.append("periferiya-piny")
    # убрать дубли, сохранить порядок
    seen, uniq = set(), []
    for x in nxt:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return {"platform": platform, "reasons": reasons,
            "structure": structure, "need_info": need_info,
            "need_manual": need_manual, "next_methods": uniq}


# ------------------------------------------------------------- калькуляторы
def voltage_divider(vin, r1, r2):
    """Делитель: R1 сверху, R2 к земле. Возвращает (Vout, ток мА)."""
    if r1 + r2 <= 0:
        raise ValueError("Сопротивления должны быть больше нуля")
    return vin * r2 / (r1 + r2), vin / (r1 + r2) * 1000.0


def divider_for_target(vin, vout, r2):
    """R1 под заданные Vin/Vout при выбранном R2."""
    if vout <= 0 or vout >= vin:
        raise ValueError("Vout должен быть между 0 и Vin")
    return r2 * (vin - vout) / vout


def baud_error(fck, baud, oversampling=16):
    """Ошибка скорости UART STM32: BRR=round(fck/baud). Возвращает
    (фактический baud, ошибка %). Норма: |ошибка| < 2% суммарно с партнёром."""
    if baud <= 0 or fck <= 0:
        raise ValueError("Частота и скорость должны быть больше нуля")
    brr = round(fck / baud)
    if brr < 1:
        raise ValueError("Скорость слишком велика для этой частоты")
    actual = fck / brr
    return actual, (actual - baud) / baud * 100.0


def ring_buffer_size(bytes_per_sec, latency_ms, margin=2.0):
    """Размер кольцевого буфера: поток * худшая задержка обработки * запас,
    округление вверх до степени двойки."""
    if bytes_per_sec <= 0 or latency_ms <= 0:
        raise ValueError("Поток и задержка должны быть больше нуля")
    need = bytes_per_sec * latency_ms / 1000.0 * margin
    size = 16
    while size < need:
        size *= 2
    return size


def battery_life_days(capacity_mah, avg_current_ma):
    if avg_current_ma <= 0:
        raise ValueError("Средний ток должен быть больше нуля")
    return capacity_mah / avg_current_ma / 24.0


def avg_current(sleep_ua, wake_ma, wake_ms, period_s):
    """Средний ток мА при периодическом пробуждении."""
    if period_s <= 0:
        raise ValueError("Период должен быть больше нуля")
    duty = (wake_ms / 1000.0) / period_s
    if duty > 1:
        raise ValueError("Пробуждение длиннее периода")
    return sleep_ua / 1000.0 * (1 - duty) + wake_ma * duty


def pid_ziegler_nichols(ku, tu):
    """Классический Ziegler-Nichols по критическому усилению Ku и периоду
    Tu (сек). Возвращает Kp, Ti, Td для параллельной формы. Это стартовая
    точка, обычно агрессивная: на практике Kp уменьшают в 2-3 раза."""
    if ku <= 0 or tu <= 0:
        raise ValueError("Ku и Tu должны быть больше нуля")
    return {"P": (0.5 * ku, None, None),
            "PI": (0.45 * ku, tu / 1.2, None),
            "PID": (0.6 * ku, tu / 2.0, tu / 8.0)}


def ntc_resistance(r_fixed, vcc, v_adc):
    """Сопротивление NTC в делителе: R_fixed сверху к Vcc, NTC к земле,
    V_adc — напряжение на NTC."""
    if v_adc <= 0 or v_adc >= vcc:
        raise ValueError("V_adc вне диапазона делителя (обрыв или КЗ?)")
    return r_fixed * v_adc / (vcc - v_adc)


def stack_estimate(local_bytes, call_depth, isr_bytes=256, margin=1.5):
    """Грубая оценка стека задачи/главного: локальные переменные самого
    глубокого вызова * глубина + кадр прерывания, с запасом. Проверять
    измерением (заполнение паттерном), а не верой."""
    return int((local_bytes * call_depth + isr_bytes) * margin)
