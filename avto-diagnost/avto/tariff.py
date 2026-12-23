"""Тарифы публичной avto-diagnost без ИИ.

Домашнее бесплатное использование: одна своя машина (марка, модель,
год), неисправности по ней без лимита, смена машины не чаще раза в
30 дней, общие методики и безопасность доступны всегда. Разделы
методик, где реально различаются марки, дома видны для своей марки.
Коммерческое использование без ИИ: все марки и машины после принятия
коммерческой лицензии, платёж 1% от дохода, одна форма отчёта раз
в квартал (см. COMMERCIAL-LICENSE).

Честно: это мягкое ограничение честного пользователя. Код открытый,
переустановка или правка файла состояния его обойдёт. Настоящая
граница — лицензия, а не этот файл. Публичная версия ничего никуда
не отправляет: состояние лежит только на компьютере пользователя.
"""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta
from pathlib import Path

BRAND_CHANGE_DAYS = 30
CAR_CHANGE_DAYS = 30
# Безопасность и базовые проверки не лимитируются никогда: человека
# с опасной неисправностью нельзя оставлять без инструкции.
EXEMPT_METHODS = {"bazovye-proverki.md", "hv-bezopasnost.md"}

# Марки парка Беларуси/СНГ, по которым есть смысл выбирать домашнюю.
BRANDS = [
    "Opel", "Volkswagen", "Skoda", "Audi", "Mercedes-Benz", "BMW",
    "Toyota", "Lexus", "Nissan", "Renault", "Dacia", "Peugeot",
    "Citroen", "Ford", "Hyundai", "Kia", "Mazda", "Mitsubishi",
    "Honda", "Volvo", "Land Rover", "Jaguar", "Porsche", "Fiat",
    "Jeep", "Subaru", "Suzuki", "Chevrolet", "Daewoo", "Lada",
    "UAZ", "GAZ", "Geely", "Belgee", "BYD", "Zeekr", "Lynk & Co",
    "Voyah", "Li Auto", "Aito", "Changan", "Deepal", "Avatr",
    "Chery", "Omoda", "Jaecoo", "Haval", "Great Wall", "Ora", "MG",
    "Dongfeng", "Hongqi", "GAC Aion", "NIO", "XPeng", "Leapmotor",
    "Neta", "Wuling", "Tesla", "MAN", "Scania", "DAF", "Iveco",
    "Cummins", "Webasto", "Eberspacher",
]

_ALIASES = {
    "мерседес": "Mercedes-Benz", "mercedes": "Mercedes-Benz",
    "фольксваген": "Volkswagen", "vw": "Volkswagen",
    "шкода": "Skoda", "ауди": "Audi", "бмв": "BMW",
    "тойота": "Toyota", "лексус": "Lexus", "ниссан": "Nissan",
    "рено": "Renault", "пежо": "Peugeot", "ситроен": "Citroen",
    "форд": "Ford", "хендай": "Hyundai", "хундай": "Hyundai",
    "киа": "Kia", "мазда": "Mazda", "митсубиси": "Mitsubishi",
    "хонда": "Honda", "вольво": "Volvo", "порше": "Porsche",
    "фиат": "Fiat", "джип": "Jeep", "субару": "Subaru",
    "сузуки": "Suzuki", "лада": "Lada", "ваз": "Lada",
    "уаз": "UAZ", "газ": "GAZ", "джили": "Geely",
    "белджи": "Belgee", "бивайди": "BYD", "зикр": "Zeekr",
    "воя": "Voyah", "воях": "Voyah", "ли авто": "Li Auto",
    "чери": "Chery", "хавал": "Haval", "тесла": "Tesla",
    "опель": "Opel", "шевроле": "Chevrolet", "дэу": "Daewoo",
}


def normalize_brand(name):
    """Привести ввод пользователя к каноническому названию марки или None."""
    raw = " ".join(str(name or "").strip().split())
    if not raw:
        return None
    low = raw.lower().replace("ё", "е")
    if low in _ALIASES:
        return _ALIASES[low]
    for brand in BRANDS:
        if brand.lower() == low:
            return brand
    return None


def state_path():
    env = os.environ.get("AVTO_DIAGNOST_TARIFF")
    return Path(env) if env else Path.home() / ".avto-diagnost-tariff.json"


def _clean_car(data):
    car = data.get("car") if isinstance(data.get("car"), dict) else {}
    brand = normalize_brand(car.get("brand") or data.get("brand"))
    if not brand:
        return None
    year = str(car.get("year") or "").strip()
    return {"brand": brand, "model": str(car.get("model") or "").strip(),
            "year": year if re.fullmatch(r"(19|20)\d\d", year) else "",
            "vin_hash": str(car.get("vin_hash") or "")}


def load_state(path=None):
    path = Path(path) if path else state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    car = _clean_car(data)
    return {
        "mode": data.get("mode") if data.get("mode") in ("home", "commercial")
                else "home",
        "car": car,
        "brand": car["brand"] if car else None,
        "car_changed_at": data.get("car_changed_at") or data.get("brand_changed_at") or "",
        "brand_changed_at": data.get("car_changed_at") or data.get("brand_changed_at") or "",
        "commercial_accepted_at": data.get("commercial_accepted_at") or "",
    }


def save_state(state, path=None):
    path = Path(path) if path else state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n",
                    encoding="utf-8")
    return path


def _parse_date(value):
    try:
        return datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


def next_car_change(state):
    """Дата, с которой домашнюю машину можно сменить, или None."""
    changed = _parse_date(state.get("car_changed_at") or state.get("brand_changed_at"))
    if not state.get("car") or changed is None:
        return None
    return changed + timedelta(days=CAR_CHANGE_DAYS)


def next_brand_change(state):
    return next_car_change(state)


def vin_hash(vin):
    """Хеш VIN для локальной привязки; сам VIN нигде не хранится."""
    raw = re.sub(r"[^A-Za-z0-9]", "", str(vin or "")).upper()
    return hashlib.sha256(raw.encode()).hexdigest() if raw else ""


def choose_car(state, brand, model="", year="", vin="", now=None):
    """Выбрать/сменить свою машину дома. ValueError, если рано."""
    canonical = normalize_brand(brand)
    if canonical is None:
        raise ValueError(f"Не знаю марку «{brand}». Список: avdiag brands")
    year = str(year or "").strip()
    if year and not re.fullmatch(r"(19|20)\d\d", year):
        raise ValueError("Год пиши четырьмя цифрами, например 1999")
    car = {"brand": canonical, "model": str(model or "").strip(),
           "year": year, "vin_hash": vin_hash(vin)}
    now = now or datetime.now()
    old = state.get("car")
    # Та же машина (та же марка и модель, VIN если задан совпал) — не смена.
    same = bool(old and old.get("brand") == car["brand"]
                and old.get("model", "").lower() == car["model"].lower()
                and (not car["vin_hash"] or not old.get("vin_hash")
                     or old.get("vin_hash") == car["vin_hash"]))
    if state.get("mode") != "commercial" and old and not same:
        allowed = next_car_change(state)
        if allowed is not None and now < allowed:
            raise ValueError(
                f"Дома бесплатно одна своя машина: {car_title(state)}. "
                f"Сменить можно с {allowed:%Y-%m-%d} (раз в {CAR_CHANGE_DAYS} дней). "
                "Много машин — коммерческий режим: avdiag commercial accept")
    if same and old.get("vin_hash") and not car["vin_hash"]:
        car["vin_hash"] = old["vin_hash"]
    state["car"] = car
    state["brand"] = canonical
    if not same:
        state["car_changed_at"] = now.isoformat(timespec="seconds")
        state["brand_changed_at"] = state["car_changed_at"]
    return state


def choose_brand(state, brand, now=None):
    """Совместимость: выбор марки = своя машина только с маркой."""
    return choose_car(state, brand, now=now)


def car_title(state):
    car = state.get("car") or {}
    if not car:
        return "машина не выбрана"
    return " ".join(x for x in [car.get("brand"), car.get("model"), car.get("year")] if x)


def parse_car_args(argv):
    """Разобрать: Opel Astra 1999 / Land Rover Discovery 2015 --vin XXX."""
    args = list(argv); vin = ""
    if "--vin" in args:
        i = args.index("--vin"); vin = args[i+1] if i+1 < len(args) else ""; del args[i:i+2]
    year = ""
    if args and re.fullmatch(r"(19|20)\d\d", args[-1]):
        year = args.pop()
    for n in (3, 2, 1):
        if len(args) >= n and normalize_brand(" ".join(args[:n])):
            return " ".join(args[:n]), " ".join(args[n:]), year, vin
    raise ValueError("Пиши так: avdiag car Opel Astra 1999 (VIN необязательно: --vin ...)")


def accept_commercial(state, now=None):
    """Принять коммерческую лицензию: все марки, 1% от дохода."""
    now = now or datetime.now()
    state["mode"] = "commercial"
    if not state.get("commercial_accepted_at"):
        state["commercial_accepted_at"] = now.isoformat(timespec="seconds")
    return state


def visible_methods(methods, state):
    """Методики, видимые на тарифе.

    Общие методики (без привязки к маркам) видны всегда. Методики по
    конкретным маркам в домашнем режиме видны только для выбранной
    марки; в коммерческом — все.
    """
    if state.get("mode") == "commercial":
        return list(methods)
    brand = (state.get("car") or {}).get("brand") or state.get("brand")
    out = []
    for method in methods:
        brands = getattr(method, "brands", []) or []
        if not brands or (brand and brand in brands):
            out.append(method)
    return out


# Разделы, где марки реально различаются: заголовок раздела называет
# марки. Дома виден раздел своей марки и общие разделы, коммерчески всё.
_SECTION_BRAND_WORDS = {
    "Volkswagen": ["volkswagen", "vag"], "Audi": ["audi", "vag"],
    "Skoda": ["skoda", "vag"], "Mercedes-Benz": ["mercedes", "мерседес"],
    "BMW": ["bmw"], "Toyota": ["toyota"], "Lexus": ["lexus"],
    "Nissan": ["nissan"], "Renault": ["renault"], "Dacia": ["dacia"],
    "Peugeot": ["peugeot"], "Citroen": ["citroën", "citroen"],
    "Opel": ["opel"], "Chevrolet": ["chevrolet"], "Ford": ["ford"],
    "Hyundai": ["hyundai"], "Kia": ["kia"], "Mazda": ["mazda"],
    "Mitsubishi": ["mitsubishi"], "Honda": ["honda"], "Volvo": ["volvo"],
    "Land Rover": ["land rover"], "Jaguar": ["jaguar"],
    "Porsche": ["porsche"], "Fiat": ["fiat"], "Jeep": ["jeep"],
    "Subaru": ["subaru"], "Suzuki": ["suzuki"], "Daewoo": ["daewoo"],
    "Lada": ["lada", "ваз"], "UAZ": ["уаз", "uaz"], "GAZ": ["газ", "gaz"],
    "Geely": ["geely"], "Belgee": ["belgee"], "BYD": ["byd"],
    "Zeekr": ["zeekr"], "Lynk & Co": ["lynk"], "Voyah": ["voyah"],
    "Li Auto": ["li auto"], "Chery": ["chery"], "Haval": ["haval"],
    "Changan": ["changan"], "MG": ["mg/saic", " mg "], "Tesla": ["tesla"],
}


def section_brands(title):
    low = " " + title.lower() + " "
    return {b for b, words in _SECTION_BRAND_WORDS.items()
            if any(w in low for w in words)}


def filter_method_text(text, state):
    """Дома убрать разделы чужих марок, оставив общую базу и свою марку."""
    if state.get("mode") == "commercial":
        return text
    own = (state.get("car") or {}).get("brand") or state.get("brand")
    out, hidden = [], 0
    parts = re.split(r"(?m)(?=^## )", text)
    for part in parts:
        m = re.match(r"## (.+)", part)
        brands = section_brands(m.group(1)) if m else set()
        if brands and own not in brands:
            hidden += 1
            continue
        out.append(part)
    if hidden:
        out.append(f"\n\n_Домашний тариф: разделов по другим маркам скрыто: {hidden}. "
                   "Общая база и своя машина открыты полностью, все марки — "
                   "коммерческий режим._\n")
    return "".join(out)


def can_start_case(state, method_filename, now=None):
    """Неисправности дома без лимита: граница — одна своя машина."""
    return True, None


def register_case(state, method_filename, now=None):
    """Кейс не лимитируется ни дома, ни коммерчески."""
    return state


def quarterly_report(income_byn, period="", name=""):
    """Одна форма квартального коммерческого отчёта, текст для отправки."""
    income = float(income_byn)
    if income < 0:
        raise ValueError("Доход не может быть отрицательным")
    due = round(income * 0.01, 2)
    return ("Отчёт avto-diagnost за квартал\n"
            f"Период: {period or '[год, квартал]'}\n"
            f"Кто: {name or '[имя / ИП / СТО]'}\n"
            f"Доход от работ с программой: {income:g} BYN\n"
            f"Платёж 1%: {due:g} BYN\n"
            "Дохода не было — этот же отчёт с нулём.\n")


def sto_payment(income_month_byn, workplaces=1, first_year=True):
    """Платёж СТО за полную версию за месяц, BYN.

    Разговорная версия для первого клиента: первый год просто
    фиксированная подписка 120 BYN первое рабочее место, 90 каждое
    следующее. Процент подключается только при большом доходе —
    выше 50 000 BYN/месяц: тогда платится большее из подписки и 1%,
    но не выше потолка 500 BYN за рабочее место. После первого года
    та же формула без порога. Честно в документах, просто в разговоре.
    """
    income = float(income_month_byn)
    places = int(workplaces)
    if income < 0:
        raise ValueError("Доход не может быть отрицательным")
    if places < 1:
        raise ValueError("Рабочих мест должно быть хотя бы одно")
    subscription = 120.0 + 90.0 * (places - 1)
    percent = income * 0.01
    cap = 500.0 * places
    if first_year and income <= 50000:
        payment = subscription
    else:
        payment = min(max(subscription, percent), cap)
    return {
        "income_byn": income,
        "workplaces": places,
        "subscription_byn": subscription,
        "percent_byn": percent,
        "cap_byn": cap,
        "payment_byn": payment, "first_year": bool(first_year),
    }


def render_tariff(state):
    lines = ["Тариф avto-diagnost (публичная версия без ИИ):"]
    if state.get("mode") == "commercial":
        lines.append("  Режим: коммерческий, все марки и машины открыты, без лимита.")
        lines.append("  Платёж: 1% от дохода от работ с программой, "
                     "отчёт и оплата ежеквартально (COMMERCIAL-LICENSE).")
        if state.get("commercial_accepted_at"):
            lines.append(f"  Лицензия принята: "
                         f"{state['commercial_accepted_at'][:10]}")
    else:
        lines.append("  Режим: домашний бесплатный, одна своя машина.")
        if state.get("car"):
            lines.append(f"  Своя машина: {car_title(state)}")
            allowed = next_car_change(state)
            if allowed is not None:
                lines.append(f"  Сменить машину можно с {allowed:%Y-%m-%d} "
                             f"(раз в {CAR_CHANGE_DAYS} дней).")
        else:
            lines.append("  Машина ещё не выбрана: avdiag car Opel Astra 1999 "
                         "(список марок: avdiag brands)")
        lines.append("  Неисправности по своей машине — без лимита. Общие "
                     "методики, безопасность и базовые проверки — всегда.")
        lines.append("  Много чужих машин — коммерческий режим: "
                     "avdiag commercial accept")
    lines.append("  Полная версия для СТО (ИИ-бот, подписчики, статистика, "
                 "обновления, контроль) — платная, обычным людям не нужна. "
                 "Расчёт: avdiag sto 10000 1")
    return "\n".join(lines)
