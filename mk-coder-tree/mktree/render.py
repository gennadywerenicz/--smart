# -*- coding: utf-8 -*-
"""Рендер результата дерева: ТЗ, RESULT, пакет модели, каркас кода, карточки."""
import json
import os
import re

from .catalog import BOARD_CAP, BRICKS, GITHUB_REPO, JOINTS
from .engine import VERSION, choice_of, gate


def _fmt(v):
    if isinstance(v, float) and v == int(v):
        return str(int(v))
    return str(v)


def approved_bricks(state):
    return [bid for bid, rec in state["bricks"].items()
            if rec.get("approved") is not None]


def joints_for(state):
    have = set(approved_bricks(state))
    return [j for j in JOINTS if j[0] in have and j[1] in have]


def completeness(state):
    """22 пункта полноты: каждый либо закрыт веткой, либо честно помечен."""
    ch = lambda n: choice_of(state, n)
    has = lambda b: b in state["bricks"]
    rows = [
        ("1. Цель и границы", ch("purpose") not in (None, "unknown", "exotic")),
        ("2. Среда", ch("environment") not in (None, "unknown")),
        ("3. Питание", has("power_input")),
        ("4. Входы", any(has(b) for b in
                          ("adc_sensor", "digital_input", "pulse_capture", "encoder"))
         or ch("measured") == "open_loop"),
        ("5. Выходы", any(has(b) for b in
                           ("pwm_output", "relay_output", "motor_output",
                            "heater_output", "dac_output"))
         or ch("purpose") in ("logger", "gateway")),
        ("6. Датчики", has("adc_sensor") or ch("measured") in
         ("digital_state", "open_loop", "position", "speed_pulse")
         or ch("purpose") != "controller"),
        ("7. Исполнительные устройства", any(has(b) for b in
         ("pwm_output", "relay_output", "motor_output", "heater_output"))
         or ch("purpose") in ("logger", "gateway")),
        ("8. Режимы и состояния", has("state_machine")),
        ("9. Время", "control_period_ms" in state["params"]
         and "fault_time_ms" in state["params"]),
        ("10. Расчёты", True),  # CALC обязан дать исполнитель в пакете модели
        ("11. ТАУ", has("filter_tau") or ch("purpose") != "controller"
         or ch("measured") in ("digital_state", "open_loop")),
        ("12. Связь", ch("communication") not in (None, "unknown")),
        ("13. Человек", ch("human") not in (None, "unknown")),
        ("14. Хранение", ch("storage_need") not in (None, "unknown")),
        ("15. Обновление", ch("update_need") not in (None, "unknown")),
        ("16. Диагностика", has("diagnostics")),
        ("17. Безопасность", has("watchdog_safety")),
        ("18. Железо абстракцией", bool(state["bricks"])),
        ("19. Ограничения профиля МК", True),
        ("20. Неизвестное", True),  # блокеры перечислены явно, а не спрятаны
        ("21. Приёмка", ch("acceptance") not in (None, "unknown")),
        ("22. Документация результата", True),
    ]
    return rows


def tz_text(state):
    ok, reasons = gate(state)
    lines = []
    lines.append("# ТЗ: %s" % state["title"])
    lines.append("")
    lines.append("Собрано деревом ветвления (%s). Каждый ответ отрезал чужие ветки "
                 "и добавил конкретные кирпичи; варианты утверждены владельцем." % VERSION)
    lines.append("")
    lines.append("Ворота перед разработкой: **%s**." %
                 ("ОТКРЫТЫ" if ok else "ЗАКРЫТЫ"))
    if reasons:
        lines.append("")
        lines.append("Причины закрытия:")
        for r in reasons:
            lines.append("- %s" % r)
    lines.append("")
    lines.append("## Путь по дереву")
    lines.append("")
    for i, p in enumerate(state["path"], 1):
        lines.append("%d. `%s` → %s" % (i, p["node"], p["label"]))
    lines.append("")
    lines.append("## Требования цифрами")
    lines.append("")
    n = 0
    for key, rec in state["params"].items():
        n += 1
        lines.append("- R-%03d `%s` = %s %s. Вопрос: %s Проверка: host-тест краёв "
                     "и стенд, если приёмка его требует."
                     % (n, key, _fmt(rec["value"]), rec["unit"], rec["question"]))
    if not state["params"]:
        lines.append("- Цифр нет: ТЗ не готово.")
    lines.append("")
    lines.append("## Кирпичи и утверждённые варианты")
    lines.append("")
    for bid, rec in state["bricks"].items():
        brick = BRICKS[bid]
        lines.append("### %s (`%s`)" % (brick["title"], bid))
        lines.append("")
        lines.append("- Назначение: %s" % brick["purpose"])
        lines.append("- Когда применять: %s" % brick["when"])
        lines.append("- Когда нельзя: %s" % brick["not_when"])
        lines.append("- Входы/выходы: %s" % brick["io"])
        if brick["caps"]:
            lines.append("- BOARD_CAP: %s" % ", ".join(
                "%s>=%d" % kv for kv in sorted(brick["caps"].items())))
        if brick["pins"]:
            lines.append("- BOARD_PIN заглушки: %s" % ", ".join(brick["pins"]))
        if brick["hw"]:
            lines.append("- HW абстракция после МК: %s" % ", ".join(brick["hw"]))
        lines.append("- Правило МК: %s" % brick["mcu_rule"])
        lines.append("- Запрещено: %s" % brick["forbidden"])
        lines.append("- Безопасное состояние: %s" % brick["safe"])
        for idx in rec["rejected"]:
            lines.append("- Отклонён владельцем вариант: %s"
                         % brick["variants"][idx]["name"])
        if rec["approved"] is not None:
            v = brick["variants"][rec["approved"]]
            lines.append("- **Утверждён владельцем вариант: %s.** %s "
                         "Когда: %s Когда нельзя: %s"
                         % (v["name"], v["advice"], v["when"], v["not_when"]))
        else:
            lines.append("- **Вариант не утверждён: кирпич в разработку не идёт.**")
        lines.append("- Карточка владельцу: `docs/cards/%s.md`; материалы владельца: %s"
                     % (bid, GITHUB_REPO))
        lines.append("- Тесты кирпича: %s" % "; ".join(brick["tests"]))
        lines.append("")
    lines.append("## Стыки между кирпичами")
    lines.append("")
    js = joints_for(state)
    if js:
        for a, b, what, rule, test in js:
            lines.append("- `%s` → `%s`: передаётся %s. Правило МК: %s Тест: %s"
                         % (a, b, what, rule, test))
    else:
        lines.append("- Стыков между утверждёнными кирпичами нет или кирпичи не утверждены.")
    lines.append("")
    lines.append("## Профиль сильного МК класса G474 (потолок, не мануал)")
    lines.append("")
    for cap, v in sorted(BOARD_CAP.items()):
        lines.append("- `%s` <= %d" % (cap, v))
    lines.append("- `BOARD_CAP_TIMER_CLK_HZ` = параметр платы, не константа модели.")
    lines.append("")
    lines.append("## Полнота: 22 пункта")
    lines.append("")
    for name, done in completeness(state):
        lines.append("- [%s] %s" % ("x" if done else " ", name))
    if state["notes"]:
        lines.append("")
        lines.append("## Заметки веток")
        lines.append("")
        for note in state["notes"]:
            lines.append("- %s" % note)
    if state["blockers"]:
        lines.append("")
        lines.append("## Блокирующее неизвестное")
        lines.append("")
        for b in state["blockers"]:
            lines.append("- %s" % b)
    lines.append("")
    return "\n".join(lines)


def result_text(state):
    ok, reasons = gate(state)
    lines = ["# RESULT: %s" % state["title"], ""]
    lines.append("Версия системы: %s" % VERSION)
    lines.append("")
    lines.append("Итог дерева: класс `%s`, кирпичей выбрано %d, утверждено %d, "
                 "цифр в ТЗ %d, стыков %d."
                 % (choice_of(state, "purpose"), len(state["bricks"]),
                    len(approved_bricks(state)), len(state["params"]),
                    len(joints_for(state))))
    lines.append("")
    lines.append("Ворота перед разработкой: **%s**." % ("ОТКРЫТЫ" if ok else "ЗАКРЫТЫ"))
    if reasons:
        lines.append("")
        for r in reasons:
            lines.append("- %s" % r)
        lines.append("")
        lines.append("Следующий шаг владельца: решить перечисленное выше. "
                     "Модель при закрытых воротах не зовётся.")
    else:
        lines.append("")
        lines.append("Следующий шаг: отдать `MODEL-PACKET.md` локальной модели или "
                     "человеку. Модель пишет только App-логику и тесты внутри "
                     "утверждённых кирпичей; драйвер конкретного МК пишет человек "
                     "по мануалу платы.")
    lines.append("")
    lines.append("Файлы: `TZ.md` — контракт; `MODEL-PACKET.md` — малый пакет "
                 "исполнителю; `firmware/` — компилируемый каркас App/Config/Board/Tests; "
                 "`state.json` — состояние дерева для продолжения.")
    lines.append("")
    return "\n".join(lines)


def packet_text(state):
    """Малый пакет слабой модели: только утверждённое, без учебника целиком."""
    ok, reasons = gate(state)
    lines = ["# Пакет исполнителю: %s" % state["title"], ""]
    if not ok:
        lines.append("СТОП. Ворота ТЗ закрыты, разработку не начинать:")
        for r in reasons:
            lines.append("- %s" % r)
        lines.append("")
        return "\n".join(lines)
    lines.append("Задача: написать App-логику и host-тесты по этому ТЗ. "
                 "Драйвер конкретного МК не писать: только BOARD_PIN_*/HW_* заглушки "
                 "с псевдокодом назначения. Пины, регистры и детали не выдумывать.")
    lines.append("")
    lines.append("## Цифры ТЗ")
    for key, rec in state["params"].items():
        lines.append("- `%s` = %s %s" % (key, _fmt(rec["value"]), rec["unit"]))
    lines.append("")
    lines.append("## Утверждённые кирпичи (других не добавлять)")
    for bid in approved_bricks(state):
        brick = BRICKS[bid]
        v = brick["variants"][state["bricks"][bid]["approved"]]
        lines.append("- `%s` %s. Вариант: %s. Правило МК: %s Запрещено: %s "
                     "Безопасное: %s Тесты: %s"
                     % (bid, brick["title"], v["name"], brick["mcu_rule"],
                        brick["forbidden"], brick["safe"], "; ".join(brick["tests"])))
    lines.append("")
    lines.append("## Стыки")
    for a, b, what, rule, test in joints_for(state):
        lines.append("- `%s` → `%s`: %s. %s Тест: %s" % (a, b, what, rule, test))
    lines.append("")
    lines.append("## Форма ответа исполнителя")
    lines.append("1. Структура файлов App/Config/Board/Tests.")
    lines.append("2. Расчёты строками `CALC имя = формула = результат единица`, "
                 "края диапазонов отдельно.")
    lines.append("3. Код App по состояниям, комментарии объясняют почему.")
    lines.append("4. Host-тесты: края, недостоверный вход, авария, reset.")
    lines.append("5. Что не сделано и что блокирует: честно, без выдуманных норм.")
    lines.append("")
    return "\n".join(lines)


def _c_ident(key):
    return re.sub(r"[^A-Z0-9_]", "_", key.upper())


def skeleton_files(state):
    """Компилируемый каркас: логика разрешения/аварии настоящая, плата — заглушки."""
    cfg = ["/* Конфигурация из цифр ТЗ. Менять только через ТЗ дерева. */",
           "#ifndef APP_CONFIG_H", "#define APP_CONFIG_H", ""]
    for key, rec in state["params"].items():
        cfg.append("/* %s, %s */" % (rec["question"], rec["unit"]))
        cfg.append("#define CFG_%s (%s)" % (_c_ident(key), _fmt(rec["value"])))
    cfg += ["", "#endif", ""]

    board = ["/* Board: заглушки под конкретную плату.",
             "   Настоящий драйвер пишет человек по мануалу выбранного МК.",
             "   Модель сюда пины и регистры не выдумывает. */",
             "#ifndef BOARD_H", "#define BOARD_H", "",
             "#include <stdbool.h>", ""]
    pins = []
    for bid in approved_bricks(state):
        pins += BRICKS[bid]["pins"]
    for pin in sorted(set(pins)):
        board.append("/* %s: назначить на реальной плате по мануалу. */" % pin)
        board.append("#define %s (-1)" % pin)
    board += ["",
              "void board_init_safe(void); /* псевдокод: все выходы безопасны до App */",
              "void board_outputs_safe(void); /* псевдокод: запрет драйверов HW */",
              "bool board_power_good(void); /* псевдокод: HW_POWER_GOOD */",
              "", "#endif", ""]

    app_h = """/* App: логика по состояниям. Драйверов конкретного МК здесь нет. */
#ifndef APP_H
#define APP_H

#include <stdbool.h>

typedef enum {
    APP_OFF = 0,
    APP_READY,
    APP_RUN,
    APP_FAULT
} app_state_t;

typedef struct {
    bool power_good;      /* питание в диапазоне ТЗ */
    bool inputs_valid;    /* все входы достоверны, обрыв не равен нулю */
    bool owner_enable;    /* явное разрешение владельца/состояния */
    bool fault;           /* авария/защита, вне регулятора */
} app_inputs_t;

typedef struct {
    app_state_t state;
    bool outputs_enabled; /* true только в RUN при всех разрешениях */
} app_t;

void app_init(app_t *app);
void app_step(app_t *app, const app_inputs_t *in);
void app_reset_fault(app_t *app, const app_inputs_t *in);

#endif
"""
    app_c = """#include "app.h"

/* Безопасное состояние по умолчанию: выходы запрещены. */
void app_init(app_t *app)
{
    app->state = APP_OFF;
    app->outputs_enabled = false;
}

/* Один период управления. Авария действует из любого состояния. */
void app_step(app_t *app, const app_inputs_t *in)
{
    if (in->fault || !in->power_good || !in->inputs_valid) {
        app->state = APP_FAULT;
        app->outputs_enabled = false;
        return;
    }
    switch (app->state) {
    case APP_OFF:
        app->state = APP_READY;
        app->outputs_enabled = false;
        break;
    case APP_READY:
        if (in->owner_enable) {
            app->state = APP_RUN;
            app->outputs_enabled = true;
        } else {
            app->outputs_enabled = false;
        }
        break;
    case APP_RUN:
        if (!in->owner_enable) {
            app->state = APP_READY;
            app->outputs_enabled = false;
        }
        break;
    case APP_FAULT:
        /* Из аварии сами не выходим: нужен явный сброс. */
        app->outputs_enabled = false;
        break;
    }
}

/* Сброс аварии только когда причина ушла и владелец не держит включение. */
void app_reset_fault(app_t *app, const app_inputs_t *in)
{
    if (app->state == APP_FAULT && !in->fault && in->power_good &&
        in->inputs_valid && !in->owner_enable) {
        app->state = APP_OFF;
        app->outputs_enabled = false;
    }
}
"""
    test_c = """#include <assert.h>
#include <stdio.h>
#include "../App/app.h"

int main(void)
{
    app_t app;
    app_inputs_t in = {true, true, false, false};
    app_init(&app);
    assert(app.state == APP_OFF && !app.outputs_enabled);
    app_step(&app, &in);
    assert(app.state == APP_READY && !app.outputs_enabled);
    in.owner_enable = true;
    app_step(&app, &in);
    assert(app.state == APP_RUN && app.outputs_enabled);
    in.fault = true;
    app_step(&app, &in);
    assert(app.state == APP_FAULT && !app.outputs_enabled);
    in.fault = false;
    app_step(&app, &in);
    assert(app.state == APP_FAULT); /* сама авария не сбрасывается */
    in.owner_enable = false;
    app_reset_fault(&app, &in);
    assert(app.state == APP_OFF);
    in.inputs_valid = false; /* обрыв входа не равен нулю величины */
    app_step(&app, &in);
    assert(app.state == APP_FAULT && !app.outputs_enabled);
    printf("host tests OK\\n");
    return 0;
}
"""
    makefile = """CC ?= cc
CFLAGS ?= -std=c99 -Wall -Wextra -Werror

test: build/test_app
\t./build/test_app

build/test_app: App/app.c Tests/test_app.c App/app.h Config/app_config.h
\tmkdir -p build
\t$(CC) $(CFLAGS) -IApp -IConfig App/app.c Tests/test_app.c -o $@

clean:
\trm -rf build
"""
    return {
        "firmware/Config/app_config.h": "\n".join(cfg),
        "firmware/Board/board.h": "\n".join(board),
        "firmware/App/app.h": app_h,
        "firmware/App/app.c": app_c,
        "firmware/Tests/test_app.c": test_c,
        "firmware/Makefile": makefile,
    }


SAMPLES = {
 "oscilloscope_capture": ["scope_arm(trigger_level_mv, pretrigger_samples);", "if (scope_triggered()) { buf = scope_dma_buffer(); scale = scope_scale(); }"],
 "foc_motor": ["clarke(ia, ib, &ialpha, &ibeta); park(ialpha, ibeta, theta, &id, &iq);", "vd = pi_id(id_ref - id); vq = pi_iq(iq_ref - iq); svpwm(vd, vq, theta);"],
 "smps_power": ["duty = pi_voltage(vout_ref - vout_meas); duty = limit(duty, 0, DUTY_MAX);", "if (iout > I_LIMIT || temp > T_LIMIT) { board_output_safe(); state = ST_FAULT; }"],
 "pwm_output": ["period = timer_clk / freq_hz; compare = period * duty_permille / 1000;", "board_pwm_set(period, compare, enable && state == ST_RUN);"],
 "adc_sensor": ["raw = board_adc_read(); valid = raw > RAW_MIN && raw < RAW_MAX;", "value = calibrate(raw); if (!valid) state = ST_FAULT;"],
}
def card_text(bid, deep=False):
    b = BRICKS[bid]
    lines = ["# %s (`%s`)" % (b["title"], bid), "",
             "- Назначение: %s" % b["purpose"],
             "- Когда применять: %s" % b["when"],
             "- Когда нельзя: %s" % b["not_when"],
             "- Входы/выходы: %s" % b["io"]]
    if b["caps"]:
        lines.append("- BOARD_CAP: %s" % ", ".join(
            "%s>=%d" % kv for kv in sorted(b["caps"].items())))
    if b["pins"]:
        lines.append("- BOARD_PIN заглушки: %s" % ", ".join(b["pins"]))
    if b["hw"]:
        lines.append("- HW абстракция: %s" % ", ".join(b["hw"]))
    lines += ["- Правило МК: %s" % b["mcu_rule"],
              "- Запрещено: %s" % b["forbidden"],
              "- Безопасное состояние: %s" % b["safe"],
              "- Тесты: %s" % "; ".join(b["tests"]),
              "- Материалы владельца: %s" % GITHUB_REPO, "",
              "## Варианты (владелец утверждает один)"]
    for i, v in enumerate(b["variants"], 1):
        lines += ["", "### Вариант %d: %s" % (i, v["name"]),
                  "- Совет: %s" % v["advice"],
                  "- Когда: %s" % v["when"],
                  "- Когда нельзя: %s" % v["not_when"]]
    if deep:
        lines += ["", "## Механизм и стыки",
                  "- Вход с valid и возрастом; недостоверное не превращается в ноль.",
                  "- Выход только из разрешённого состояния; авария вне фильтра управления.",
                  "- Период, задержка, джиттер и время аварии цифрами ТЗ, тест стыка обязателен.",
                  "- HW после МК с пределами тока, тепла, защиты и разъёма; детали по даташитам.",
                  "", "## Код-образец (каркас, не драйвер МК)", "```c",
                  "typedef enum { ST_OFF, ST_READY, ST_RUN, ST_FAULT } app_state_t;",
                  "typedef struct { int32_t value; bool valid; uint32_t age_ms; } sample_t;",
                  "static app_state_t state = ST_OFF;",
                  "void app_step(sample_t in, uint32_t now_ms) {",
                  "    if (!in.valid || in.age_ms > APP_MAX_AGE_MS) { state = ST_FAULT; board_output_safe(); return; }",
                  "    switch (state) {",
                  "    case ST_OFF: board_output_safe(); if (owner_enable()) state = ST_READY; break;",
                  "    case ST_READY: if (start_condition(in)) state = ST_RUN; break;",
                  "    case ST_RUN: board_output_apply(limit_value(in.value)); break;",
                  "    case ST_FAULT: board_output_safe(); break; }",
                  "    (void)now_ms; }", *SAMPLES.get(bid, []), "```",
                  "- Регистры, пины и драйвер пишет владелец по мануалу МК.",
                  "", "## Проверка цифрами",
                  "- Края, обрыв/короткое, reset/brownout, потеря связи, авария за время ТЗ, переполнение.",
                  "- CALC: период, разрешение, задержка фильтра, ток/тепло, время отключения; сверка стендом."]
    lines.append("")
    return "\n".join(lines)


def write_project(state, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    files = {
        "TZ.md": tz_text(state),
        "RESULT.md": result_text(state),
        "MODEL-PACKET.md": packet_text(state),
    }
    files.update(skeleton_files(state))
    for rel, text in files.items():
        path = os.path.join(out_dir, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    with open(os.path.join(out_dir, "state.json"), "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    with open(os.path.join(out_dir, "bricks.json"), "w", encoding="utf-8") as f:
        json.dump({bid: {"approved_variant":
                          (BRICKS[bid]["variants"][rec["approved"]]["name"]
                           if rec["approved"] is not None else None),
                          "rejected": [BRICKS[bid]["variants"][i]["name"]
                                       for i in rec["rejected"]]}
                   for bid, rec in state["bricks"].items()},
                  f, ensure_ascii=False, indent=2)
    return sorted(files) + ["state.json", "bricks.json"]


def write_cards(cards_dir):
    os.makedirs(cards_dir, exist_ok=True)
    for bid in BRICKS:
        with open(os.path.join(cards_dir, bid + ".md"), "w", encoding="utf-8") as f:
            f.write(card_text(bid))
    index = ["# Карточки кирпичей", ""]
    for bid in sorted(BRICKS):
        index.append("- [%s](%s.md) — %s" % (bid, bid, BRICKS[bid]["title"]))
    index.append("")
    with open(os.path.join(cards_dir, "INDEX.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(index))
