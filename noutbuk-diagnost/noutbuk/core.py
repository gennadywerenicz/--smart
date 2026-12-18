"""Ядро noutbuk-diagnost: каталог, поиск, чек-листы, журнал ремонтов."""
import json, os, re
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
METHODS = ROOT / "methods"
CATALOG = ROOT / "data" / "catalog.json"

TYPES = [
    ("obychn", "Обычный ноутбук"),
    ("igrov", "Игровой / рабочая станция"),
    ("ultrabuk", "Ультрабук / тонкий"),
    ("zashish", "Защищённый (Toughbook и подобные)"),
    ("apple", "Apple MacBook"),
    ("hrombuk", "Chromebook"),
]

SYMPTOMS = [
    ("ne-vklyuchaetsya", "Не включается, нет реакции"),
    ("vklyuchaetsya-net-izobrazheniya", "Включается, нет изображения"),
    ("net-podsvetki", "Изображение есть, нет подсветки"),
    ("ne-zaryazhaetsya", "Не заряжается / батарея"),
    ("peregrev", "Перегрев, шум, выключается под нагрузкой"),
    ("zavisaet-siniy-ekran", "Зависает, синий экран, перезагрузка"),
    ("klaviatura-tachpad", "Клавиатура или тачпад"),
    ("wifi-porty", "Wi-Fi, USB, порты, звук"),
    ("posle-zaliva", "После залития"),
    ("korpus-petli", "Корпус, петли, крышка"),
    ("bios", "BIOS, прошивка, не видит диск"),
    ("obshaya", "Общая проверка / перед покупкой"),
]

def load_catalog():
    return json.loads(CATALOG.read_text(encoding="utf-8"))

def method_title(path):
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return Path(path).stem

def all_methods():
    cat = load_catalog()["methods"]
    out = []
    for name in sorted(cat):
        p = METHODS / name
        if p.exists():
            out.append({"file": name, "path": p, "title": method_title(p),
                        "types": cat[name].get("types", []),
                        "symptoms": cat[name].get("symptoms", [])})
    return out

def filter_methods(type_id=None, symptom_id=None):
    res = []
    for m in all_methods():
        if type_id and m["types"] and type_id not in m["types"]:
            continue
        if symptom_id and symptom_id not in m["symptoms"]:
            continue
        res.append(m)
    return res

def search_methods(query):
    q = query.lower()
    hits = []
    for m in all_methods():
        text = m["path"].read_text(encoding="utf-8").lower()
        n = text.count(q)
        if n:
            hits.append((n, m))
    return [m for _, m in sorted(hits, key=lambda x: -x[0])]

STOP = {"не", "и", "на", "в", "с", "но", "а", "то", "при", "после", "очень"}

def symptom_search(complaint):
    words = [w for w in re.findall(r"[a-zа-яё0-9]+", complaint.lower())
             if len(w) > 2 and w not in STOP]
    scored = []
    for m in all_methods():
        text = m["path"].read_text(encoding="utf-8").lower()
        matched = [w for w in words if w in text]
        score = sum(text.count(w) for w in matched)
        if score:
            scored.append((score, matched, m))
    scored.sort(key=lambda x: -x[0])
    return [(m, matched) for _, matched, m in scored[:8]]

def extract_checklist(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    steps, inside = [], False
    for line in lines:
        if line.startswith("## "):
            inside = "чек-лист" in line.lower()
            continue
        if inside:
            s = line.strip()
            mm = re.match(r"^(?:\d+[.)]|[-*])\s+(.*)", s)
            if mm:
                steps.append(mm.group(1).replace("**", ""))
            elif steps and s and not s.startswith("|"):
                steps[-1] += " " + s.replace("**", "")
    return steps

class Protocol:
    def __init__(self, laptop, symptom, title):
        self.laptop, self.symptom, self.title = laptop, symptom, title
        self.rows = []
    def add(self, step, result):
        self.rows.append((step, result))
    def text(self):
        out = [f"# Протокол: {self.title}", "",
               f"- Дата: {datetime.now():%Y-%m-%d %H:%M}",
               f"- Ноутбук: {self.laptop}", f"- Жалоба: {self.symptom}", ""]
        for i, (s, r) in enumerate(self.rows, 1):
            out.append(f"{i}. {s}\n   Результат: {r}")
        return "\n".join(out) + "\n"

class Journal:
    def __init__(self, base=None):
        self.base = Path(base or os.environ.get(
            "NOUTBUK_ZHURNAL", Path.home() / "noutbuk-diagnost-zhurnal"))
    def save(self, protocol, conclusion, parts="", cost=""):
        self.base.mkdir(parents=True, exist_ok=True)
        (self.base / "protokoly").mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        pfile = self.base / "protokoly" / f"{stamp}.md"
        pfile.write_text(protocol.text() +
                         f"\nВывод: {conclusion}\nДетали: {parts}\nСтоимость: {cost}\n",
                         encoding="utf-8")
        rec = {"date": stamp, "laptop": protocol.laptop,
               "symptom": protocol.symptom, "title": protocol.title,
               "conclusion": conclusion, "parts": parts, "cost": cost,
               "file": str(pfile)}
        with open(self.base / "zhurnal.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        with open(self.base / "zhurnal.md", "a", encoding="utf-8") as f:
            f.write(f"- {stamp} {protocol.laptop}: {protocol.symptom} -> "
                    f"{conclusion} ({parts}, {cost})\n")
        return rec
    def records(self, query=""):
        f = self.base / "zhurnal.jsonl"
        if not f.exists():
            return []
        recs = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines() if x.strip()]
        if query:
            q = query.lower()
            recs = [r for r in recs if q in json.dumps(r, ensure_ascii=False).lower()]
        return recs[-20:]
