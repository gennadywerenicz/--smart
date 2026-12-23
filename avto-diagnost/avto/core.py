"""Ядро avto-diagnost: каталог методик, чек-листы, протокол.

Методики лежат отдельными markdown-файлами в methods/, привязка к типам
авто и симптомам — в data/catalog.json. Программа не выдумывает нормы:
она ведёт по методике и записывает результат каждого шага в протокол.
"""
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
METHODS_DIR = ROOT / "methods"
CATALOG_PATH = ROOT / "data" / "catalog.json"


@dataclass
class Method:
    filename: str
    title: str
    vehicles: list
    symptoms: list
    hv: bool
    path: Path
    brands: list = field(default_factory=list)

    def text(self):
        return self.path.read_text(encoding="utf-8")


def load_catalog(path=CATALOG_PATH):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def method_title(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return Path(path).stem


def list_methods(catalog=None, methods_dir=METHODS_DIR):
    catalog = catalog or load_catalog()
    meta = catalog.get("methods", {})
    out = []
    for path in sorted(Path(methods_dir).glob("*.md")):
        m = meta.get(path.name, {})
        out.append(Method(
            filename=path.name,
            title=method_title(path),
            vehicles=m.get("vehicles", []),
            symptoms=m.get("symptoms", []),
            hv=bool(m.get("hv", False)),
            path=path,
            brands=m.get("brands", []),
        ))
    # HV-безопасность всегда первой для гибрида/электро.
    out.sort(key=lambda x: (x.filename != "hv-bezopasnost.md", x.filename))
    return out


def filter_methods(methods, vehicle=None, symptom=None):
    out = []
    for m in methods:
        if vehicle and m.vehicles and vehicle not in m.vehicles:
            continue
        if symptom and symptom != "obshaya" and m.symptoms and symptom not in m.symptoms:
            continue
        out.append(m)
    return out


def search_methods(methods, query):
    q = query.strip().lower()
    if not q:
        return []
    hits = []
    for m in methods:
        text = m.text()
        if q in m.title.lower() or q in text.lower():
            hits.append(m)
    return hits


_STEP_RE = re.compile(r"^\s*(?:[-*]\s*\[[ xX]\]\s*|\d+[.)]\s+)(.+)$")


def extract_checklist(text):
    """Шаги чек-листа: нумерованные пункты и чекбоксы из раздела чек-листа.

    Если раздела с «чек» в заголовке нет, берём все нумерованные пункты
    документа. Вложенные строки-продолжения приклеиваем к шагу.
    """
    lines = text.splitlines()
    in_check = False
    seen_check_heading = any(
        line.startswith("#") and "чек" in line.lower() for line in lines)
    steps = []
    for line in lines:
        if line.startswith("## "):
            in_check = "чек" in line.lower()
            continue
        if line.startswith("#"):
            continue
        if seen_check_heading and not in_check:
            continue
        m = _STEP_RE.match(line)
        if m:
            steps.append(m.group(1).strip())
        elif steps and line.strip() and (line.startswith("  ") or line.startswith("\t")):
            steps[-1] += " " + line.strip()
    return steps


def sections(text):
    """Разбить markdown на разделы по заголовкам ##."""
    out = []
    title = "Начало"
    buf = []
    for line in text.splitlines():
        if line.startswith("## "):
            if buf:
                out.append((title, "\n".join(buf).strip()))
            title = line[3:].strip()
            buf = []
        elif line.startswith("# "):
            continue
        else:
            buf.append(line)
    if buf:
        out.append((title, "\n".join(buf).strip()))
    return [(t, b) for t, b in out if b]


@dataclass
class Protocol:
    vehicle: str
    symptom: str
    method_title: str
    results: list = field(default_factory=list)  # (шаг, результат, заметка)
    car: str = ""
    complaint: str = ""
    conclusion: str = ""
    parts: str = ""
    cost: str = ""
    created_at: str = ""

    def add(self, step, result, note=""):
        self.results.append((step, result, note))

    def render(self):
        stamp = self.created_at or f"{datetime.now():%Y-%m-%d %H:%M}"
        lines = [
            "# Протокол диагностики",
            "",
            f"Дата: {stamp}",
            f"Тип авто: {self.vehicle}",
            f"Характер неисправности: {self.symptom}",
            f"Методика: {self.method_title}",
        ]
        if self.car:
            lines.append(f"Машина: {self.car}")
        if self.complaint:
            lines.append(f"Жалоба: {self.complaint}")
        if self.conclusion:
            lines.append(f"Вывод/причина: {self.conclusion}")
        if self.parts:
            lines.append(f"Детали и работы: {self.parts}")
        if self.cost:
            lines.append(f"Стоимость: {self.cost}")
        lines += [
            "",
            "## Шаги и результаты",
            "",
        ]
        for i, (step, result, note) in enumerate(self.results, 1):
            lines.append(f"{i}. [{result}] {step}")
            if note:
                lines.append(f"   Заметка: {note}")
        bad = [r for r in self.results if r[1] == "отклонение"]
        lines += ["", "## Итог", ""]
        if bad:
            lines.append(f"Отклонений найдено: {len(bad)}. "
                         "Причину искать по ветвлению методики от первого отклонения, "
                         "а не заменой деталей по списку.")
        else:
            lines.append("Отклонений по пройденным шагам не записано. "
                         "Если жалоба осталась, неисправность не воспроизведена "
                         "или нужна методика по другой системе.")
        lines.append("")
        lines.append("Нормы в методике — ориентиры; точная норма и процедура — "
                     "мануал конкретной модели.")
        return "\n".join(lines) + "\n"

    def save(self, directory=None):
        directory = Path(directory) if directory else Path.home() / "avto-diagnost-protokoly"
        directory.mkdir(parents=True, exist_ok=True)
        name = f"protokol-{datetime.now():%Y%m%d-%H%M%S}.md"
        path = directory / name
        suffix = 2
        while path.exists():
            path = directory / f"{path.stem}-{suffix}.md"
            suffix += 1
        path.write_text(self.render(), encoding="utf-8")
        return path


# ---------------------------------------------------------------------------
# Поиск по симптому свободными словами
# ---------------------------------------------------------------------------

_STOP_WORDS = {
    "и", "или", "а", "но", "на", "в", "во", "с", "со", "у", "к", "по",
    "при", "после", "до", "не", "нет", "очень", "сильно", "иногда",
    "машина", "авто", "двигатель", "мотор", "когда", "если", "то",
}

_SYNONYMS = {
    "не заводится": ["не заводится", "нет запуска", "не запускается",
                     "стартер", "запуск"],
    "не крутит": ["стартер не крутит", "нет запуска", "запуск", "стартер"],
    "крутит не заводится": ["не заводится", "нет запуска", "топливо",
                            "зажигание", "датчик коленвала"],
    "троит": ["троит", "пропуски", "неровная работа", "зажигание",
              "форсунки", "компрессия"],
    "глохнет": ["глохнет", "останавливается", "питание", "топливо",
                "датчик коленвала"],
    "нет тяги": ["нет тяги", "потеря мощности", "турбина", "расходомер",
                 "топливо", "dpf"],
    "большой расход": ["расход", "лямбда", "коррекции", "maf", "map"],
    "разряжается": ["утечка тока", "разряжается", "аккумулятор", "сон",
                    "зарядка 12 в"],
    "нет зарядки": ["нет зарядки", "генератор", "зарядка 12 в", "реле"],
    "перегрев": ["перегрев", "вентилятор", "охлаждение", "термостат"],
    "не заряжается": ["не заряжается", "зарядка", "obc", "порт зарядки"],
    "нет ready": ["нет ready", "готовность", "изоляция", "контакторы",
                  "12 в", "bms"],
    "дым": ["дым", "форсунки", "турбина", "компрессия", "dpf", "egr"],
    "черный дым": ["чёрный дым", "дым", "воздух", "турбина", "форсунки"],
    "белый дым": ["белый дым", "охлаждение", "форсунки", "момент впрыска"],
    "вибрация": ["вибрация", "пропуски", "подушки", "форсунки", "маховик"],
    "стук": ["стук", "подшипники", "форсунки", "грм", "пневма"],
    "коробка": ["коробка", "акпп", "мехатроник", "адаптация"],
    "пневма": ["пневма", "airmatic", "компрессор", "баллоны", "уровень"],
    "ключ": ["ключ", "иммобилайзер", "добавление ключа", "полная потеря"],
    "ошибка": ["ошибки", "obd", "расшифровка", "стоп-кадр"],
    "can": ["can", "шина", "связь", "блоки не отвечают"],
    "батарея": ["батарея", "ячейки", "разбежка", "bms", "изоляция"],
    "подогреватель": ["подогреватель", "webasto", "eberspächer"],
    "подушки": ["srs", "подушки", "восстановление"],
    "тнвд": ["тнвд", "vp44", "psg", "давление", "форсунки"],
    "расходомер": ["расходомер", "maf", "map", "воздух"],
    "купить": ["покупка", "проверка перед покупкой", "полный скан"],
    "покупка": ["покупка", "проверка перед покупкой", "полный скан"],
}


def _normalize(text):
    return (text or "").lower().replace("ё", "е")


def _tokens(text):
    words = re.findall(r"[a-zа-я0-9]+", _normalize(text))
    return [w for w in words if len(w) > 2 and w not in _STOP_WORDS]


def _stem(word):
    """Грубая русская основа: хватает для поиска, не для лингвистики."""
    for ending in ("иями", "ями", "ами", "ого", "его", "ому", "ему",
                   "ыми", "ими", "ов", "ев", "ам", "ям", "ах", "ях",
                   "ую", "юю", "ая", "яя", "ое", "ее", "ые", "ие",
                   "ый", "ий", "ой", "ать", "ять", "еть", "ить",
                   "ает", "яет", "еет", "ует", "ают", "яют",
                   "ал", "ял", "ла", "ло", "ли", "а", "я", "е", "и",
                   "о", "у", "ю", "ы", "й"):
        if len(word) > len(ending) + 3 and word.endswith(ending):
            return word[:-len(ending)]
    return word


def search_by_symptom(methods, query, vehicle=None, limit=10):
    """Ранжированный поиск методики по жалобе свободными словами.

    Возвращает список словарей: method, score, matched. Сначала точные
    фразы и синонимы, потом основы слов в заголовке, симптомах и тексте.
    """
    q = _normalize(query).strip()
    if not q:
        return []
    phrases = [q]
    for key, values in _SYNONYMS.items():
        if key in q:
            phrases.extend(values)
    query_tokens = _tokens(q)
    query_stems = {_stem(w) for w in query_tokens}
    results = []
    for method in methods:
        if vehicle and method.vehicles and vehicle not in method.vehicles:
            continue
        title = _normalize(method.title)
        text = _normalize(method.text())
        symptom_text = " ".join(method.symptoms).replace("-", " ")
        score = 0
        matched = []
        for phrase in dict.fromkeys(phrases):
            phrase_n = _normalize(phrase)
            if phrase_n in title:
                score += 30
                matched.append(phrase)
            elif phrase_n in symptom_text:
                score += 20
                matched.append(phrase)
            elif phrase_n in text:
                score += 8
                matched.append(phrase)
        title_stems = {_stem(w) for w in _tokens(title)}
        symptom_stems = {_stem(w) for w in _tokens(symptom_text)}
        text_stems = {_stem(w) for w in _tokens(text)}
        for stem in query_stems:
            if stem in title_stems:
                score += 12
                matched.append(stem)
            elif stem in symptom_stems:
                score += 8
                matched.append(stem)
            elif stem in text_stems:
                score += 2
                matched.append(stem)
        if score:
            results.append({
                "method": method,
                "score": score,
                "matched": sorted(set(matched)),
            })
    results.sort(key=lambda item: (-item["score"], item["method"].filename))
    return results[:limit]


# ---------------------------------------------------------------------------
# Журнал ремонтов с протоколами
# ---------------------------------------------------------------------------

@dataclass
class RepairJournal:
    """Журнал ремонтов: JSONL-индекс, Markdown-сводка и файлы протоколов.

    По умолчанию живёт в ~/avto-diagnost-zhurnal/. JSONL нужен программе
    для поиска, Markdown — человеку глазами, протоколы лежат отдельными
    файлами в подпапке protokoly/.
    """
    directory: object = None

    def __post_init__(self):
        self.directory = (Path(self.directory) if self.directory
                          else Path.home() / "avto-diagnost-zhurnal")

    @property
    def index_path(self):
        return self.directory / "zhurnal.jsonl"

    @property
    def summary_path(self):
        return self.directory / "zhurnal.md"

    @property
    def protocols_dir(self):
        return self.directory / "protokoly"

    def add_protocol(self, protocol, car="", complaint="", conclusion="",
                     parts="", cost=""):
        if car:
            protocol.car = car
        if complaint:
            protocol.complaint = complaint
        if conclusion:
            protocol.conclusion = conclusion
        if parts:
            protocol.parts = parts
        if cost:
            protocol.cost = cost
        if not protocol.created_at:
            protocol.created_at = f"{datetime.now():%Y-%m-%d %H:%M}"
        self.directory.mkdir(parents=True, exist_ok=True)
        protocol_path = protocol.save(self.protocols_dir)
        bad = [r for r in protocol.results if r[1] == "отклонение"]
        entry = {
            "date": protocol.created_at,
            "car": protocol.car,
            "vehicle": protocol.vehicle,
            "symptom": protocol.symptom,
            "complaint": protocol.complaint,
            "method": protocol.method_title,
            "conclusion": protocol.conclusion,
            "parts": protocol.parts,
            "cost": protocol.cost,
            "deviations": len(bad),
            "steps": len(protocol.results),
            "protocol": str(protocol_path),
        }
        with self.index_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        self._append_summary(entry)
        return entry

    def _append_summary(self, entry):
        new_file = not self.summary_path.exists()
        with self.summary_path.open("a", encoding="utf-8") as fh:
            if new_file:
                fh.write("# Журнал ремонтов avto-diagnost\n\n")
            fh.write(f"## {entry['date']} — {entry['car'] or entry['vehicle']}\n\n")
            fh.write(f"- Жалоба: {entry['complaint'] or entry['symptom']}\n")
            fh.write(f"- Методика: {entry['method']}\n")
            fh.write(f"- Шагов: {entry['steps']}, отклонений: "
                     f"{entry['deviations']}\n")
            if entry["conclusion"]:
                fh.write(f"- Вывод/причина: {entry['conclusion']}\n")
            if entry["parts"]:
                fh.write(f"- Детали и работы: {entry['parts']}\n")
            if entry["cost"]:
                fh.write(f"- Стоимость: {entry['cost']}\n")
            fh.write(f"- Протокол: {entry['protocol']}\n\n")

    def entries(self):
        if not self.index_path.exists():
            return []
        out = []
        for line in self.index_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return out

    def search(self, query):
        q = _normalize(query)
        if not q:
            return self.entries()
        return [entry for entry in self.entries()
                if q in _normalize(json.dumps(entry, ensure_ascii=False))]

    def render(self, entries=None):
        entries = self.entries() if entries is None else entries
        if not entries:
            return "Журнал ремонтов пуст."
        lines = []
        for i, entry in enumerate(entries, 1):
            lines.append(
                f"{i}. {entry.get('date', '')} | "
                f"{entry.get('car') or entry.get('vehicle', '')} | "
                f"{entry.get('complaint') or entry.get('symptom', '')} | "
                f"отклонений: {entry.get('deviations', 0)}")
            if entry.get("conclusion"):
                lines.append(f"   Вывод: {entry['conclusion']}")
            if entry.get("parts"):
                lines.append(f"   Детали/работы: {entry['parts']}")
            if entry.get("cost"):
                lines.append(f"   Стоимость: {entry['cost']}")
            lines.append(f"   Протокол: {entry.get('protocol', '')}")
        return "\n".join(lines)


# ---------------------------------------------------------------------------
# ASCII-осциллограммы для терминала
# ---------------------------------------------------------------------------

def ascii_waveform(samples, width=64, height=11, title="", unit="В",
                   zero_line=True):
    """Нарисовать сигнал символами: форма видна прямо в терминале.

    samples — список чисел. График не заменяет осциллограф: он показывает
    форму, полярность, паузы и относительную амплитуду, а точные вольты и
    миллисекунды записываются цифрами в протокол.
    """
    values = [float(v) for v in samples]
    if not values:
        return "Нет данных для осциллограммы."
    if len(values) > width:
        step = len(values) / float(width)
        values = [values[int(i * step)] for i in range(width)]
    low = min(values + ([0.0] if zero_line else []))
    high = max(values + ([0.0] if zero_line else []))
    if high == low:
        high = low + 1.0
    rows = [[" " for _ in range(len(values))] for _ in range(height)]

    def row_for(value):
        ratio = (value - low) / (high - low)
        return height - 1 - int(round(ratio * (height - 1)))

    if zero_line and low <= 0 <= high:
        zero_row = row_for(0.0)
        for x in range(len(values)):
            rows[zero_row][x] = "-"
    prev_row = None
    for x, value in enumerate(values):
        row = row_for(value)
        if prev_row is not None and abs(row - prev_row) > 1:
            start, end = sorted((prev_row, row))
            for fill in range(start, end + 1):
                if rows[fill][x] == " ":
                    rows[fill][x] = "|"
        rows[row][x] = "*"
        prev_row = row
    lines = []
    if title:
        lines.append(title)
    lines.append(f"верх: {high:g} {unit}, низ: {low:g} {unit}, "
                 f"точек: {len(values)}")
    for row in rows:
        lines.append("".join(row).rstrip())
    lines.append("время ->")
    return "\n".join(lines)


def _pulse_train(periods=4, high=5.0, low=0.0, duty=0.5, points=64):
    out = []
    for i in range(points):
        phase = (i / float(points) * periods) % 1.0
        out.append(high if phase < duty else low)
    return out


def _sine_missing_tooth(points=64):
    out = []
    for i in range(points):
        phase = i / float(points)
        if 0.78 < phase < 0.90:
            out.append(0.0)
        else:
            out.append(4.0 * math.sin(phase * math.pi * 12))
    return out


OSCILLOGRAMS = {
    "kolenval-induktivnyy": {
        "title": "ДПКВ индуктивный: синусоида с пропуском зуба",
        "unit": "В",
        "samples": _sine_missing_tooth(),
        "note": "Амплитуда растёт с оборотами; пропуск зуба — длинная пауза. "
                "Нет сигнала: зазор, стружка, обрыв, задающий диск.",
    },
    "holl": {
        "title": "Датчик Холла: прямоугольный сигнал 0 -> питание",
        "unit": "В",
        "samples": _pulse_train(periods=4, high=5.0, low=0.0, duty=0.5),
        "note": "Фронты чистые, верх равен питанию 5 или 12 В. "
                "Сигнал есть, синхронизации нет: фазы или задающие диски.",
    },
    "forsunka": {
        "title": "Форсунка бензин: питание и открытие по массе",
        "unit": "В",
        "samples": [14, 14, 14, 14, 1, 1, 1, 1, 1, 1, 45, 14, 14, 14,
                    14, 14, 14, 14, 1, 1, 1, 1, 1, 1, 45, 14, 14, 14],
        "note": "Провал к массе — открытие, всплеск после закрытия — "
                "индуктивный выброс. Длительность импульса важнее красоты.",
    },
    "katushka": {
        "title": "Катушка зажигания, первичная цепь",
        "unit": "В",
        "samples": [14, 14, 14, 1, 1, 1, 1, 1, 1, 80, 45, 20, 14, 14,
                    14, 14, 1, 1, 1, 1, 1, 1, 80, 45, 20, 14, 14, 14],
        "note": "Накопление тока, затем резкий обрыв и всплеск. "
                "Вторичную цепь обычным щупом не меряют без делителя.",
    },
    "lambda": {
        "title": "Лямбда узкополосная: переключения 0,1 <-> 0,9 В",
        "unit": "В",
        "samples": [0.1, 0.15, 0.8, 0.9, 0.85, 0.2, 0.1, 0.12, 0.75,
                    0.9, 0.8, 0.18, 0.1, 0.15, 0.82, 0.9, 0.7, 0.2],
        "note": "Живая лямбда переключается; зависание вверху или внизу — "
                "сначала топливо, воздух, выхлоп и подогрев, потом датчик.",
    },
    "map": {
        "title": "MAP: холостые, резкий газ, возврат",
        "unit": "В",
        "samples": [4.4, 4.4, 1.2, 1.1, 1.2, 1.1, 1.3, 3.8, 4.3, 4.4,
                    2.0, 1.2, 1.1, 1.2, 1.1, 1.2],
        "note": "Зажигание включено — около атмосферного, холостые ниже, "
                "резкий газ — рост к атмосферному без провалов.",
    },
    "can": {
        "title": "CAN-H/CAN-L условно: доминантные уровни",
        "unit": "В",
        "samples": [2.5, 2.5, 3.5, 3.5, 2.5, 3.5, 2.5, 2.5, 3.5, 3.5,
                    3.5, 2.5, 3.5, 2.5, 2.5, 2.5],
        "note": "ASCII показывает только идею. CAN проверяют сопротивлением "
                "шины, уровнями H/L и осциллографом двумя каналами.",
    },
    "shim": {
        "title": "ШИМ: скважность меняется, частота постоянна",
        "unit": "В",
        "samples": _pulse_train(periods=6, high=12.0, low=0.0, duty=0.35),
        "note": "Вентилятор, РХХ, клапаны VP44 и регуляторы: смотрим частоту, "
                "скважность, питание под нагрузкой и ток.",
    },
    "pedal": {
        "title": "Электронная педаль: две дорожки",
        "unit": "В",
        "samples": [0.5, 0.7, 1.0, 1.4, 1.9, 2.5, 3.2, 4.0, 4.5, 4.0,
                    3.2, 2.5, 1.9, 1.4, 1.0, 0.7, 0.5],
        "note": "Одна дорожка растёт, вторая обычно вдвое ниже или обратная. "
                "Расхождение дорожек ЭБУ видит как аварию.",
    },
}


def list_oscillograms():
    return [(key, value["title"]) for key, value in OSCILLOGRAMS.items()]


def render_oscillogram(name):
    item = OSCILLOGRAMS.get(name)
    if item is None:
        known = ", ".join(OSCILLOGRAMS)
        return f"Не знаю осциллограмму «{name}». Доступны: {known}"
    return (ascii_waveform(item["samples"], title=item["title"],
                           unit=item["unit"])
            + "\n" + item["note"])


# ---------------------------------------------------------------------------
# Калькуляторы: падение напряжения и утечка тока
# ---------------------------------------------------------------------------

_RESISTIVITY = {
    "copper": 0.0175,   # Ом*мм2/м при 20 C
    "медь": 0.0175,
    "aluminum": 0.028,
    "aluminium": 0.028,
    "алюминий": 0.028,
}


def voltage_drop(current_a, length_m=None, cross_section_mm2=None,
                 resistance_ohm=None, material="copper", round_trip=True,
                 system_voltage=12.0):
    """Падение напряжения на проводе или измеренном сопротивлении.

    Если задано resistance_ohm, считаем по нему. Иначе по длине и сечению:
    R = rho * L / S. round_trip=True учитывает прямой и обратный провод.
    """
    current = float(current_a)
    if resistance_ohm is not None:
        resistance = float(resistance_ohm)
    else:
        if length_m is None or cross_section_mm2 is None:
            raise ValueError("Нужны длина и сечение или сопротивление")
        rho = _RESISTIVITY.get(str(material).lower())
        if rho is None:
            raise ValueError("Материал: copper/медь или aluminum/алюминий")
        length = float(length_m) * (2.0 if round_trip else 1.0)
        resistance = rho * length / float(cross_section_mm2)
    drop = current * resistance
    percent = drop / float(system_voltage) * 100.0 if system_voltage else 0.0
    power = drop * current
    if drop <= 0.1:
        verdict = "норма для большинства силовых цепей"
    elif drop <= 0.3:
        verdict = "допустимо только если мануал разрешает; искать запас"
    elif drop <= 0.5:
        verdict = "много: потребитель недополучает питание"
    else:
        verdict = "аварийно много: цепь, масса или сечение не годятся"
    return {
        "current_a": current,
        "resistance_ohm": resistance,
        "drop_v": drop,
        "percent": percent,
        "power_w": power,
        "verdict": verdict,
    }


def parasitic_draw(current_ma, battery_ah=60.0, reserve_percent=50.0):
    """Утечка тока: сколько съедает в сутки и на сколько хватит батареи."""
    current_a = float(current_ma) / 1000.0
    ah_per_day = current_a * 24.0
    usable_ah = float(battery_ah) * float(reserve_percent) / 100.0
    days_to_reserve = usable_ah / ah_per_day if ah_per_day else float("inf")
    days_to_empty = float(battery_ah) / ah_per_day if ah_per_day else float("inf")
    if current_ma <= 30:
        verdict = "обычно норма для спящей машины"
    elif current_ma <= 50:
        verdict = "верхняя граница, смотреть комплектацию и сон блоков"
    elif current_ma <= 100:
        verdict = "много: батарея будет садиться на стоянке"
    else:
        verdict = "авария: потребитель не спит или цепь замкнута"
    return {
        "current_ma": float(current_ma),
        "ah_per_day": ah_per_day,
        "days_to_reserve": days_to_reserve,
        "days_to_empty": days_to_empty,
        "verdict": verdict,
    }


def render_voltage_drop(result):
    return (f"Ток: {result['current_a']:g} А\n"
            f"Сопротивление цепи: {result['resistance_ohm']:.4f} Ом\n"
            f"Падение напряжения: {result['drop_v']:.3f} В "
            f"({result['percent']:.1f}% от системы)\n"
            f"Тепло на плохом участке: {result['power_w']:.1f} Вт\n"
            f"Вывод: {result['verdict']}")


def render_parasitic_draw(result):
    return (f"Утечка: {result['current_ma']:g} мА\n"
            f"Съедает: {result['ah_per_day']:.2f} А·ч в сутки\n"
            f"До резервного уровня батареи: "
            f"{result['days_to_reserve']:.1f} суток\n"
            f"До полного разряда по расчёту: "
            f"{result['days_to_empty']:.1f} суток\n"
            f"Вывод: {result['verdict']}")
