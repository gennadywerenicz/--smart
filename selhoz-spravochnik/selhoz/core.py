"""Ядро справочника: каталог видов, разделы, поиск, журнал заметок.

Данные лежат отдельными Markdown-файлами:
    data/zhivotnye/<категория>/<вид>.md
    data/rasteniya/<категория>/<вид>.md
Каждый файл: заголовок "# Название", строка "Ключевые слова: ..." и
разделы "## ...". Программа не хранит список видов в коде: каталог
строится сканированием папок, новый файл вида подхватывается сам.
"""
import json
import os
import re
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

GROUPS = {
    "zhivotnye": "Животные",
    "rasteniya": "Растения",
    "derevnya": "Деревенская база знаний",
}

CATEGORY_TITLES = {
    "krupnyy-rogatyy-skot": "Крупный рогатый скот",
    "melkiy-rogatyy-skot": "Мелкий рогатый скот",
    "svini": "Свиньи",
    "kroliki": "Кролики",
    "nutrii": "Нутрии",
    "loshadi": "Лошади",
    "ptitsa": "Птица",
    "ryba": "Рыба",
    "pchely": "Пчёлы",
    "drugie": "Другие животные",
    "ovoshchi": "Овощи и зелень",
    "zernovye-tekhnicheskie": "Зерновые и технические",
    "kormovye": "Кормовые культуры",
    "plodovye": "Плодовые деревья",
    "derevya": "Деревья: орехи, лесные и хозяйственные",
    "yagodnye": "Ягодные кустарники и лианы",
    "griby": "Грибы",
    "pryanye-lekarstvennye": "Пряные и лекарственные",
    "kalendar": "Годовой календарь",
    "zemlya": "Земля и участок",
    "voda": "Вода и водопой",
    "navoz": "Навоз и помёт",
    "pastbishche": "Пастбище и выпас",
    "teplitsa": "Теплица и рассада",
    "sad": "Сад",
    "zashchita": "Вредители и защита",
    "ekstrenno": "Экстренно: спасти урожай и поголовье",
    "hozyaystvo": "Хозяйство как система",
    "zagotovka-kormov": "Заготовка кормов",
    "hranenie": "Хранение",
    "pererabotka": "Домашняя переработка",
    "napitki": "Пиво, вино и агроусадьба: закон и практика",
    "uboy": "Убой и разделка",
    "zima": "Зима в хозяйстве",
    "dengi": "Деньги хозяйства",
    "dokumenty": "Документы и продажа",
    "zagotovki": "Заготовки и хранение",
    "dom": "Дом, дрова и отопление",
    "instrumenty": "Инструменты и техника",
    "pogoda": "Погода и приметы",
    "lyudi": "Соседи, продажа, документы",
    "pervyy-god": "Первый год в деревне",
}

# Порядок категорий в меню; незнакомые папки идут в конец по алфавиту.
CATEGORY_ORDER = list(CATEGORY_TITLES.keys())


class Species:
    """Один вид: файл данных, название, ключевые слова, разделы."""

    def __init__(self, group, category, slug, path):
        self.group = group
        self.category = category
        self.slug = slug
        self.path = path
        self.title = slug
        self.keywords = ""
        self.sections = []  # [(заголовок, текст), ...]
        self._load()

    def _load(self):
        with open(self.path, encoding="utf-8") as f:
            text = f.read()
        current_title = None
        current_lines = []
        for line in text.splitlines():
            if line.startswith("# ") and current_title is None and not self.sections:
                self.title = line[2:].strip()
            elif line.startswith("Ключевые слова:"):
                self.keywords = line.split(":", 1)[1].strip()
            elif line.startswith("## "):
                if current_title is not None:
                    self.sections.append((current_title, "\n".join(current_lines).strip()))
                current_title = line[3:].strip()
                current_lines = []
            elif current_title is not None:
                current_lines.append(line)
        if current_title is not None:
            self.sections.append((current_title, "\n".join(current_lines).strip()))

    @property
    def group_title(self):
        return GROUPS.get(self.group, self.group)

    @property
    def category_title(self):
        return CATEGORY_TITLES.get(self.category, self.category)

    def full_text(self):
        parts = [self.title, self.keywords]
        for title, body in self.sections:
            parts.append(title)
            parts.append(body)
        return "\n".join(parts)


def load_catalog(data_dir=None):
    """Сканирует data/ и возвращает {группа: {категория: [Species, ...]}}."""
    data_dir = data_dir or DATA
    catalog = {}
    for group in GROUPS:
        group_dir = os.path.join(data_dir, group)
        categories = {}
        if os.path.isdir(group_dir):
            for category in sorted(os.listdir(group_dir)):
                cat_dir = os.path.join(group_dir, category)
                if not os.path.isdir(cat_dir):
                    continue
                species = []
                for name in sorted(os.listdir(cat_dir)):
                    if name.endswith(".md"):
                        species.append(Species(group, category, name[:-3],
                                               os.path.join(cat_dir, name)))
                if species:
                    species.sort(key=lambda s: s.title.lower())
                    categories[category] = species
        # порядок категорий по CATEGORY_ORDER, остальные в конец
        ordered = {}
        for cat in CATEGORY_ORDER:
            if cat in categories:
                ordered[cat] = categories.pop(cat)
        for cat in sorted(categories):
            ordered[cat] = categories[cat]
        catalog[group] = ordered
    return catalog


def all_species(catalog):
    result = []
    for group in catalog.values():
        for species_list in group.values():
            result.extend(species_list)
    return result


def find_species(catalog, slug):
    for sp in all_species(catalog):
        if sp.slug == slug:
            return sp
    return None


# Латинские буквы-двойники: городской человек печатает "замop" с
# латинской o и p, поиск обязан это понять.
_HOMOGLYPHS = str.maketrans({
    "a": "а", "b": "в", "c": "с", "e": "е", "h": "н", "k": "к",
    "m": "м", "o": "о", "p": "р", "t": "т", "x": "х", "y": "у",
})


def _normalize(text):
    text = text.lower().replace("ё", "е")
    # Двойники заменяем только в словах с кириллицей, чтобы не ломать
    # английские термины в ключевых словах.
    words = []
    for word in re.split(r"(\s+)", text):
        if re.search(r"[а-я]", word):
            word = word.translate(_HOMOGLYPHS)
        words.append(word)
    return "".join(words)


def stem_word(word):
    """Грубая основа слова: лошади/лошадь/лошадью находят друг друга."""
    if len(word) > 6:
        return word[:-2]
    if len(word) > 4:
        return word[:-1]
    return word


def search(catalog, query, limit=15):
    """Поиск по названию, ключевым словам и тексту разделов.

    Возвращает [(Species, заголовок_раздела_или_None, счёт), ...],
    лучшие первыми. Заголовок раздела — где совпадение сильнее всего,
    чтобы сразу открыть нужный раздел, а не весь файл.
    """
    words = [stem_word(w) for w in
             re.split(r"[^0-9a-zа-я]+", _normalize(query)) if len(w) > 2]
    if not words:
        return []
    results = []
    for sp in all_species(catalog):
        title_n = _normalize(sp.title)
        keywords_n = _normalize(sp.keywords)
        score = 0
        best_section = None
        best_section_score = 0
        for word in words:
            if word in title_n:
                score += 10
            if word in keywords_n:
                score += 6
        for sec_title, body in sp.sections:
            sec_score = 0
            body_n = _normalize(body)
            sec_title_n = _normalize(sec_title)
            for word in words:
                if word in sec_title_n:
                    sec_score += 4
                sec_score += min(body_n.count(word), 5)
            if sec_score > best_section_score:
                best_section_score = sec_score
                best_section = sec_title
            score += sec_score
        if score > 0:
            results.append((sp, best_section if best_section_score > 0 else None, score))
    results.sort(key=lambda item: -item[2])
    return results[:limit]


# --- Журнал заметок -------------------------------------------------------

def journal_path():
    return os.environ.get(
        "SELHOZ_JOURNAL",
        os.path.join(ROOT, "data", "journal.jsonl"),
    )


def journal_add(text, species_slug=None, path=None):
    path = path or journal_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    entry = {
        "time": time.strftime("%Y-%m-%d %H:%M"),
        "species": species_slug,
        "text": text.strip(),
    }
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


# --- Калькулятор себестоимости -------------------------------------------
# Цен в программе нет: пользователь вводит свои. Считается только
# арифметика: корм + прочие расходы, делённые на количество продукции.

def cost_breakdown(feed_kg, feed_price_per_kg, other_costs, product_qty):
    """Себестоимость единицы продукции по своим цифрам.

    Возвращает dict: feed_cost, total_cost, per_unit, feed_share_pct.
    """
    if product_qty <= 0:
        raise ValueError("количество продукции должно быть больше нуля")
    if feed_kg < 0 or feed_price_per_kg < 0 or other_costs < 0:
        raise ValueError("расход и цены не могут быть отрицательными")
    feed_cost = feed_kg * feed_price_per_kg
    total_cost = feed_cost + other_costs
    return {
        "feed_cost": feed_cost,
        "total_cost": total_cost,
        "per_unit": total_cost / product_qty,
        "feed_share_pct": (100.0 * feed_cost / total_cost) if total_cost else 0.0,
    }


def egg_cost(feed_g_per_day, days, eggs, feed_price_per_kg, other_costs=0.0):
    """Себестоимость одного яйца: корм несушки за период / число яиц."""
    feed_kg = feed_g_per_day / 1000.0 * days
    return cost_breakdown(feed_kg, feed_price_per_kg, other_costs, eggs)


def milk_cost(feed_kg_per_day, feed_price_per_kg, liters_per_day,
              other_costs_per_day=0.0):
    """Себестоимость литра молока по суточному рациону и удою."""
    return cost_breakdown(feed_kg_per_day, feed_price_per_kg,
                          other_costs_per_day, liters_per_day)


def meat_cost(feed_conversion, gain_kg, feed_price_per_kg, other_costs=0.0):
    """Себестоимость кг привеса: конверсия (кг корма на кг привеса)."""
    feed_kg = feed_conversion * gain_kg
    return cost_breakdown(feed_kg, feed_price_per_kg, other_costs, gain_kg)


def journal_read(path=None):
    path = path or journal_path()
    if not os.path.exists(path):
        return []
    entries = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    return entries
