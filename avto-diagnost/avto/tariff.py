"""Тарифы публичной avto-diagnost без ИИ.

Домашнее бесплатное использование: одна выбранная марка, смена не чаще
раза в 30 дней, общие методики доступны всегда. Коммерческое
использование без ИИ: все марки после принятия коммерческой лицензии,
платёж 1% от дохода, отчёт ежеквартально (см. COMMERCIAL-LICENSE).

Честно: это мягкое ограничение честного пользователя. Код открытый,
переустановка или правка файла состояния его обойдёт. Настоящая
граница — лицензия, а не этот файл. Публичная версия ничего никуда
не отправляет: состояние лежит только на компьютере пользователя.
"""
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

BRAND_CHANGE_DAYS = 30
CASE_PERIOD_DAYS = 7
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


def load_state(path=None):
    path = Path(path) if path else state_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {
        "mode": data.get("mode") if data.get("mode") in ("home", "commercial")
                else "home",
        "brand": normalize_brand(data.get("brand")),
        "brand_changed_at": data.get("brand_changed_at") or "",
        "commercial_accepted_at": data.get("commercial_accepted_at") or "",
        "case_method": data.get("case_method") or "",
        "case_started_at": data.get("case_started_at") or "",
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


def next_brand_change(state):
    """Дата, с которой домашнюю марку можно сменить, или None."""
    changed = _parse_date(state.get("brand_changed_at"))
    if not state.get("brand") or changed is None:
        return None
    return changed + timedelta(days=BRAND_CHANGE_DAYS)


def choose_brand(state, brand, now=None):
    """Выбрать/сменить домашнюю марку. ValueError, если рано или марка чужая."""
    canonical = normalize_brand(brand)
    if canonical is None:
        raise ValueError(
            f"Не знаю марку «{brand}». Список: avdiag brands")
    now = now or datetime.now()
    if state.get("mode") == "commercial":
        state["brand"] = canonical
        state["brand_changed_at"] = now.isoformat(timespec="seconds")
        return state
    if state.get("brand") == canonical:
        return state
    allowed = next_brand_change(state)
    if allowed is not None and now < allowed:
        raise ValueError(
            f"Домашняя марка сейчас {state['brand']}. Сменить можно "
            f"с {allowed:%Y-%m-%d} (раз в {BRAND_CHANGE_DAYS} дней). "
            "Все марки сразу — коммерческий режим: avdiag commercial accept")
    state["brand"] = canonical
    state["brand_changed_at"] = now.isoformat(timespec="seconds")
    return state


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
    brand = state.get("brand")
    out = []
    for method in methods:
        brands = getattr(method, "brands", []) or []
        if not brands or (brand and brand in brands):
            out.append(method)
    return out


def next_case_date(state):
    """Дата, с которой домашнему пользователю можно новую неисправность."""
    started = _parse_date(state.get("case_started_at"))
    if not state.get("case_method") or started is None:
        return None
    return started + timedelta(days=CASE_PERIOD_DAYS)


def can_start_case(state, method_filename, now=None):
    """Можно ли начать кейс неисправности на этом тарифе.

    Дома бесплатно: одна неисправность в неделю. Ту же методику в
    течение недели можно продолжать и перезапускать. Безопасность и
    базовые проверки — всегда. Коммерческий режим и СТО — без лимита.
    Возвращает (можно, дата_следующей_или_None).
    """
    if state.get("mode") == "commercial":
        return True, None
    if method_filename in EXEMPT_METHODS:
        return True, None
    now = now or datetime.now()
    allowed = next_case_date(state)
    if allowed is None or now >= allowed:
        return True, None
    if state.get("case_method") == method_filename:
        return True, allowed
    return False, allowed


def register_case(state, method_filename, now=None):
    """Записать начало кейса. ValueError, если недельный лимит исчерпан."""
    now = now or datetime.now()
    ok, allowed = can_start_case(state, method_filename, now=now)
    if not ok:
        raise ValueError(
            f"Дома бесплатно одна неисправность в неделю. Текущая: "
            f"{state.get('case_method')}. Новую можно с "
            f"{allowed:%Y-%m-%d}. Безопасность и базовые проверки "
            "открыты всегда, без лимита — коммерческий режим: "
            "avdiag commercial accept")
    if (state.get("mode") != "commercial"
            and method_filename not in EXEMPT_METHODS
            and state.get("case_method") != method_filename):
        state["case_method"] = method_filename
        state["case_started_at"] = now.isoformat(timespec="seconds")
    return state


def sto_payment(income_month_byn, workplaces=1):
    """Платёж СТО за полную версию за месяц, BYN.

    Подписка 120 BYN первое рабочее место, 90 каждое следующее.
    Подписка засчитывается в 1% от дохода: платится большее из
    подписки и 1%, но не выше потолка 500 BYN за рабочее место.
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
    payment = min(max(subscription, percent), cap)
    return {
        "income_byn": income,
        "workplaces": places,
        "subscription_byn": subscription,
        "percent_byn": percent,
        "cap_byn": cap,
        "payment_byn": payment,
    }


def render_tariff(state):
    lines = ["Тариф avto-diagnost (публичная версия без ИИ):"]
    if state.get("mode") == "commercial":
        lines.append("  Режим: коммерческий, все марки открыты.")
        lines.append("  Платёж: 1% от дохода от работ с программой, "
                     "отчёт и оплата ежеквартально (COMMERCIAL-LICENSE).")
        if state.get("commercial_accepted_at"):
            lines.append(f"  Лицензия принята: "
                         f"{state['commercial_accepted_at'][:10]}")
    else:
        lines.append("  Режим: домашний бесплатный, одна марка.")
        if state.get("brand"):
            lines.append(f"  Выбранная марка: {state['brand']}")
            allowed = next_brand_change(state)
            if allowed is not None:
                lines.append(f"  Сменить марку можно с {allowed:%Y-%m-%d} "
                             f"(раз в {BRAND_CHANGE_DAYS} дней).")
        else:
            lines.append("  Марка ещё не выбрана: avdiag brand Opel "
                         "(список: avdiag brands)")
        lines.append("  Одна неисправность в неделю; ту же можно продолжать. "
                     "Безопасность и базовые проверки — всегда.")
        allowed_case = next_case_date(state)
        if allowed_case is not None and state.get("case_method"):
            lines.append(f"  Текущая неисправность: {state['case_method']}, "
                         f"новая с {allowed_case:%Y-%m-%d}.")
        lines.append("  Общие методики доступны всегда. Все марки и без "
                     "лимита недели — коммерческий режим: "
                     "avdiag commercial accept")
    lines.append("  Полная версия для СТО (ИИ-бот, подписчики, статистика, "
                 "обновления, контроль) — платная, обычным людям не нужна. "
                 "Расчёт: avdiag sto 10000 1")
    return "\n".join(lines)
