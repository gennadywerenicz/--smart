"""Ядро avto-diagnost: каталог методик, чек-листы, протокол.

Методики лежат отдельными markdown-файлами в methods/, привязка к типам
авто и симптомам — в data/catalog.json. Программа не выдумывает нормы:
она ведёт по методике и записывает результат каждого шага в протокол.
"""
import json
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

    def add(self, step, result, note=""):
        self.results.append((step, result, note))

    def render(self):
        lines = [
            "# Протокол диагностики",
            "",
            f"Дата: {datetime.now():%Y-%m-%d %H:%M}",
            f"Тип авто: {self.vehicle}",
            f"Характер неисправности: {self.symptom}",
            f"Методика: {self.method_title}",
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
        path.write_text(self.render(), encoding="utf-8")
        return path
