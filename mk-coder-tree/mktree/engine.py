# -*- coding: utf-8 -*-
"""Двигатель дерева: очередь вопросов, утверждения вариантов, ворота ТЗ."""
import copy
import json
import os
import re

from .catalog import BOARD_CAP, BRICKS
from .tree import COMMON, NODES

VERSION = "mk-coder-tree 2.12 v46-truth-tables-reference-app (2026-12-30)"
UNKNOWN_TOKENS = {"?", "не знаю", "незнаю", "позже", "unknown"}
YES = {"д", "да", "y", "yes", "+"}
NO = {"н", "нет", "n", "no", "-"}


class AnswerError(ValueError):
    pass


def new_state(title):
    return {
        "version": VERSION,
        "title": title,
        "queue": [{"type": "node", "id": "purpose"}],
        "path": [],            # выбранные ветки по порядку
        "bricks": {},          # brick -> {"approved": idx|None, "rejected": [idx]}
        "params": {},          # key -> {"value": number, "unit": str, "question": str}
        "blockers": [],        # разработка не открывается
        "notes": [],
        "history": [],         # снимки для команды «назад»
        "done": False,
    }


def save_state(state, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def load_state(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def current(state):
    return state["queue"][0] if state["queue"] else None


def _snapshot(state):
    snap = copy.deepcopy(state)
    snap["history"] = []
    state["history"].append(snap)


def go_back(state):
    if not state["history"]:
        raise AnswerError("Назад некуда: это первый вопрос.")
    prev = state["history"].pop()
    prev["history"] = state["history"]
    state.clear()
    state.update(prev)


def _add_blocker(state, text):
    if text not in state["blockers"]:
        state["blockers"].append(text)


def _insert_front(state, items):
    state["queue"] = items + state["queue"]


def _brick_items(state, brick_ids):
    items = []
    for bid in brick_ids:
        if bid not in BRICKS:
            raise KeyError("Нет кирпича в каталоге: " + bid)
        if bid in state["bricks"]:
            continue
        if any(q.get("type") == "variant" and q.get("brick") == bid
               for q in state["queue"]):
            continue
        state["bricks"][bid] = {"approved": None, "rejected": []}
        items.append({"type": "variant", "brick": bid, "index": 0})
    return items


def _param_items(state, params, source):
    items = []
    for spec in params:
        if spec["key"] in state["params"]:
            continue
        if any(q.get("type") == "param" and q["spec"]["key"] == spec["key"]
               for q in state["queue"]):
            continue
        items.append({"type": "param", "spec": spec, "source": source})
    return items


def answer(state, token):
    """Один короткий ответ на текущий вопрос. Ошибка не меняет состояние."""
    item = current(state)
    if item is None:
        raise AnswerError("Вопросов больше нет: ТЗ заполнено.")
    token = (token or "").strip()
    if token.lower() == "назад":
        go_back(state)
        return "back"
    if not token:
        raise AnswerError("Пустой ответ не принимается. Ответь коротко или «не знаю».")
    if len(token) > 60:
        raise AnswerError(
            "Слишком длинный ответ (%d знаков). Один вопрос — один короткий ответ; "
            "нюансы задаются следующими вопросами дерева." % len(token))

    # Сначала проверяем, потом меняем: ошибка не портит состояние.
    if item["type"] == "node":
        node = NODES[item["id"]]
        low = token.lower()
        if low in UNKNOWN_TOKENS:
            _snapshot(state)
            state["queue"].pop(0)
            _add_blocker(state, "Не решено: %s" % node["question"])
            state["path"].append({"node": item["id"], "choice": "unknown",
                                   "label": "Не знаю / решить позже"})
            if item["id"] == "purpose":
                _insert_front(state, [{"type": "node", "id": n} for n in COMMON])
            _finish_if_empty(state)
            return "unknown"
        if low in {"другое", "экзотика", "other"}:
            _snapshot(state)
            state["queue"].pop(0)
            _add_blocker(state, "Экзотика вне дерева на вопросе: %s "
                                 "Нужна отдельная карточка кирпича и решение владельца."
                                 % node["question"])
            state["path"].append({"node": item["id"], "choice": "exotic",
                                   "label": "Другое/экзотика вне дерева"})
            if item["id"] == "purpose":
                _insert_front(state, [{"type": "node", "id": n} for n in COMMON])
            _finish_if_empty(state)
            return "exotic"
        choice = None
        if token.isdigit():
            idx = int(token) - 1
            if 0 <= idx < len(node["choices"]):
                choice = node["choices"][idx]
        else:
            for c in node["choices"]:
                if c["id"] == low:
                    choice = c
                    break
        if choice is None:
            raise AnswerError("Нет такого варианта. Введи номер, код варианта, "
                              "«не знаю» или «другое».")
        _snapshot(state)
        state["queue"].pop(0)
        state["path"].append({"node": item["id"], "choice": choice["id"],
                               "label": choice["label"]})
        if choice.get("note"):
            state["notes"].append(choice["note"])
        front = _brick_items(state, choice["bricks"])
        front += _param_items(state, choice["params"], item["id"])
        front += [{"type": "node", "id": n} for n in choice["next"]]
        _insert_front(state, front)
        _finish_if_empty(state)
        return choice["id"]

    if item["type"] == "variant":
        low = token.lower()
        if low.isdigit():
            bid, idx = item["brick"], int(low) - 1
            if 0 <= idx < len(BRICKS[bid]["variants"]):
                _snapshot(state); state["queue"].pop(0)
                state["bricks"][bid]["approved"] = idx
                deps = BRICKS[bid]["variants"][idx].get("bricks", [])
                _insert_front(state, _brick_items(state, deps)); _finish_if_empty(state)
                return "approved"
        if low not in YES and low not in NO:
            raise AnswerError("Вариант утверждается явно: «д» — утвердить, "
                              "«н» — отклонить и показать следующий.")
        _snapshot(state)
        state["queue"].pop(0)
        bid, idx = item["brick"], item["index"]
        if low in YES:
            state["bricks"][bid]["approved"] = idx
            # Зависимости варианта (внешний ADC -> интерфейс) спрашиваем сразу,
            # иначе стык потеряется между кирпичами.
            deps = BRICKS[bid]["variants"][idx].get("bricks", [])
            _insert_front(state, _brick_items(state, deps))
            _finish_if_empty(state)
            return "approved"
        state["bricks"][bid]["rejected"].append(idx)
        nxt = idx + 1
        if nxt < len(BRICKS[bid]["variants"]):
            _insert_front(state, [{"type": "variant", "brick": bid, "index": nxt}])
        else:
            _add_blocker(state, "Все варианты кирпича «%s» отклонены владельцем. "
                                 "Нужен новый вариант или другая ветка."
                                 % BRICKS[bid]["title"])
        _finish_if_empty(state)
        return "rejected"

    if item["type"] == "param":
        spec = item["spec"]
        if token.lower() in UNKNOWN_TOKENS:
            _snapshot(state)
            state["queue"].pop(0)
            _add_blocker(state, "Нет цифры: %s (%s)" % (spec["question"], spec["unit"]))
            _finish_if_empty(state)
            return "unknown"
        value = parse_number(token, spec)
        _snapshot(state)
        state["queue"].pop(0)
        state["params"][spec["key"]] = {
            "value": value, "unit": spec["unit"], "question": spec["question"]}
        _finish_if_empty(state)
        return spec["key"]

    raise AnswerError("Неизвестный тип вопроса: %r" % (item,))


def parse_number(token, spec):
    # Одна цифра и, если хочется, единица. Слова-туман и абзацы не проходят.
    m = re.fullmatch(r"([+-]?\d+(?:[.,]\d+)?)\s*([A-Za-zА-Яа-яЁё°%]{0,6})", token.strip())
    if not m:
        raise AnswerError("Нужна одна цифра в %s, например «%s». Текст без цифры "
                          "в ТЗ не попадает." % (spec["unit"], _example(spec)))
    unit = m.group(2)
    if unit and unit.lower() != spec["unit"].lower():
        raise AnswerError("Единица не та: вопрос в %s, а введено «%s»."
                          % (spec["unit"], unit))
    value = float(m.group(1).replace(",", "."))
    if spec.get("integer"):
        if value != int(value):
            raise AnswerError("Нужно целое число в %s." % spec["unit"])
        value = int(value)
    if value < spec["min"] or value > spec["max"]:
        raise AnswerError("Вне допустимого диапазона дерева: %s..%s %s. "
                          "Если цифра настоящая, это выход за профиль/ветку — "
                          "ответь «не знаю» и решай отдельно."
                          % (_fmt(spec["min"]), _fmt(spec["max"]), spec["unit"]))
    return value


def _example(spec):
    v = spec["min"] if spec["min"] > 0 else 1
    return _fmt(v)


def _fmt(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def _finish_if_empty(state):
    state["done"] = not state["queue"]


def run_answers(state, tokens):
    """Ответы по порядку, как в интерактивном режиме. Для примеров и тестов."""
    for i, tok in enumerate(tokens, 1):
        if current(state) is None:
            raise AnswerError("Лишний ответ №%d «%s»: вопросов уже нет." % (i, tok))
        try:
            answer(state, tok)
        except AnswerError as e:
            raise AnswerError("Ответ №%d «%s»: %s" % (i, tok, e))
    return state


def choice_of(state, node_id):
    for p in state["path"]:
        if p["node"] == node_id:
            return p["choice"]
    return None


def cross_problems(state):
    """Проверки стыков решений между ветками. Не путать с блокерами ответов."""
    problems = []
    p = {k: v["value"] for k, v in state["params"].items()}

    def pair(a, b, label):
        if a in p and b in p and not p[a] < p[b]:
            problems.append("%s: минимум %s не меньше максимума %s."
                            % (label, _fmt(p[a]), _fmt(p[b])))

    pair("meas_min", "meas_max", "Диапазон измерения")
    pair("supply_min_v", "supply_max_v", "Диапазон питания")
    pair("pwm_freq_min_hz", "pwm_freq_max_hz", "Диапазон частоты PWM")
    pair("dac_min_v", "dac_max_v", "Диапазон DAC")
    pair("env_temp_min_c", "env_temp_max_c", "Температура среды")

    if choice_of(state, "gateway_a") and \
            choice_of(state, "gateway_a") == choice_of(state, "gateway_b"):
        problems.append("Шлюз: обе стороны одинаковые — это не шлюз, а повтор ветки.")
    if choice_of(state, "update_need") == "by_link" and \
            choice_of(state, "communication") in (None, "none", "unknown"):
        problems.append("Обновление по связи выбрано, а связи с владельцем нет.")
    if choice_of(state, "diagnostics_level") == "by_link" and \
            choice_of(state, "communication") in (None, "none", "unknown"):
        problems.append("Диагностика по связи выбрана, а связи с владельцем нет.")
    for brick, node, label in (
            ("pwm_output", "pwm_command_source", "источник команды PWM"),
            ("diagnostics", "diagnostics_writer", "кто пишет diagnostics")):
        if brick in state["bricks"] and choice_of(state, node) in (
                None, "unknown", "exotic", "not_applicable"):
            problems.append(
                "Не решено в ТЗ: %s. Выполни migrate и ответь только на "
                "новые вопросы, всё ТЗ перезаполнять не надо." % label)
    if choice_of(state, "purpose") == "logger" and \
            choice_of(state, "storage_need") in ("none",) and \
            choice_of(state, "communication") in ("none",):
        problems.append("Логгер без хранения и без связи: данным некуда деваться.")
    # Авария быстрее периода управления не может ждать программный цикл.
    if "fault_time_ms" in p and "control_period_ms" in p and \
            p["fault_time_ms"] < p["control_period_ms"]:
        prot = state["bricks"].get("protection_interlock", {})
        if prot.get("approved") not in (1, 2):
            problems.append(
                "Авария за %s мс быстрее периода управления %s мс, а утверждённая "
                "защита не аппаратная. Нужен HW предел или больший срок аварии."
                % (_fmt(p["fault_time_ms"]), _fmt(p["control_period_ms"])))
    # Потолок профиля сильного МК класса G474.
    used = {}
    for bid, rec in state["bricks"].items():
        if rec.get("approved") is None:
            continue
        for cap, n in BRICKS[bid]["caps"].items():
            used[cap] = used.get(cap, 0) + n
    channel_params = {
        "pwm_channels": "BOARD_CAP_PWM_CHANNELS",
        "adc_channels": "BOARD_CAP_ADC_CHANNELS",
        "digital_channels": "BOARD_CAP_GPIO_COUNT",
    }
    for key, cap in channel_params.items():
        if key in p:
            used[cap] = max(used.get(cap, 0), int(p[key]))
    for cap, n in sorted(used.items()):
        if n > BOARD_CAP[cap]:
            problems.append("%s: нужно %d, потолок профиля %d. Проект не влезает "
                            "в базовый сильный МК." % (cap, n, BOARD_CAP[cap]))
    return problems


JOINT_DECISION_NODES = ("pwm_command_source", "diagnostics_writer")


def missing_joint_decisions(state):
    """Новые решения стыков, которых нет в старом state.json."""
    queued = {q.get("id") for q in state["queue"] if q.get("type") == "node"}
    return [node for node in JOINT_DECISION_NODES
            if choice_of(state, node) is None and node not in queued]


def queue_missing_joint_decisions(state):
    """Миграция старого ТЗ: добавить только недостающие вопросы в конец."""
    missing = missing_joint_decisions(state)
    state["queue"].extend({"type": "node", "id": node} for node in missing)
    if missing:
        state["done"] = False
        state["version"] = VERSION
    return missing


def realism_warnings(state):
    """Проверка реалистичности цифрами и рекомендации владельцу.
    Предупреждение не спорит с владельцем, но показывает цену решения."""
    w=[]; p={k:v["value"] for k,v in state["params"].items()}
    if p.get("load_current_max_a",0)>=20:
        w.append("Ток нагрузки %s А: проверь провод, разъём, тепло драйвера и защиту; рекомендация — HW предел и замер нагрева на стенде."%_fmt(p["load_current_max_a"]))
    if p.get("logic_current_max_ma",999)<=5:
        w.append("Ток логики %s мА очень мал для МК+дисплея; рекомендация — пересчитать потребление по даташитам или поднять предел."%_fmt(p["logic_current_max_ma"]))
    if p.get("fault_time_ms",999)<=5:
        w.append("Авария за %s мс: программный цикл может не успеть; рекомендация — аппаратный компаратор/драйвер с защитой HW."%_fmt(p["fault_time_ms"]))
    if p.get("pwm_freq_max_hz",0)>=100000 and p.get("duty_step_percent",99)<=0.1:
        w.append("PWM %s Гц с шагом %s%% требует высокого timer_clk; рекомендация — CALC разрешения таймера до выбора МК."%(_fmt(p["pwm_freq_max_hz"]),_fmt(p["duty_step_percent"])))
    if p.get("supply_max_v",0)-p.get("supply_min_v",0)>=12:
        w.append("Широкий диапазон питания %s..%s В: проверь тепло стабилизатора и броски; рекомендация — импульсный DC/DC или готовый модуль."%(_fmt(p["supply_min_v"]),_fmt(p["supply_max_v"])))
    return w

def gate(state):
    """Ворота перед разработкой. Возвращает (открыты, причины закрытия)."""
    reasons = list(state["blockers"])
    if state["queue"]:
        reasons.append("ТЗ не дозаполнено: осталось вопросов %d." % len(state["queue"]))
    for bid, rec in sorted(state["bricks"].items()):
        if rec.get("approved") is None and not any(
                BRICKS[bid]["title"] in b for b in state["blockers"]):
            reasons.append("Кирпич «%s» не утверждён владельцем."
                           % BRICKS[bid]["title"])
    reasons += cross_problems(state)
    return (not reasons), reasons
