# -*- coding: utf-8 -*-
"""mk-coder-tree: ТЗ нисходящим деревом ветвления к кирпичам.

Использование:
  python3 main.py version
  python3 main.py init ~/test-tree "Контроллер вентилятора"
  python3 main.py tz ~/test-tree
  python3 main.py tz ~/test-tree --answers examples/ntc-fan.answers.txt
  python3 main.py status ~/test-tree
  python3 main.py migrate ~/test-tree
  python3 main.py bricks [brick_id]
  python3 main.py run-model ~/test-tree [qwen2.5-coder:3b] [--predict 2048] [--ctx 6144]
  python3 main.py validate-model ~/test-tree
  python3 main.py run-model-files ~/test-tree [qwen2.5-coder:7b] [--strong-model qwen2.5-coder:32b]
  python3 main.py validate-model-files ~/test-tree

Один вопрос — один короткий ответ. Вариант кирпича владелец утверждает
явно («д») или отклоняет («н», тогда предлагается следующий вариант).
«не знаю» не прячется: разработка при закрытых воротах не начинается.
«назад» возвращает предыдущий вопрос.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from mktree.catalog import BRICKS, GITHUB_REPO
from mktree.engine import (VERSION, AnswerError, answer, choice_of, current, gate,
                           queue_missing_joint_decisions, realism_warnings,
                           load_state, new_state, run_answers, save_state)
from mktree.render import card_text, write_project
from mktree import modelcheck
from mktree.tree import NODES


def format_question(state):
    item = current(state)
    if item is None:
        return "Вопросов нет. ТЗ заполнено."
    lines = []
    done_path = " → ".join(p["label"] for p in state["path"][-3:])
    if done_path:
        lines.append("Путь: ... %s" % done_path)
    if item["type"] == "node":
        node = NODES[item["id"]]
        lines.append("")
        lines.append(node["question"])
        for i, c in enumerate(node["choices"], 1):
            extra = ""
            if c["bricks"]:
                extra = "  [кирпичи: %s]" % ", ".join(c["bricks"])
            lines.append("  %d. %s%s" % (i, c["label"], extra))
        lines.append("  ?. Не знаю / решить позже (разработку это заблокирует)")
        lines.append("  другое. Экзотика вне дерева (нужна отдельная карточка)")
        lines.append("Ответ: номер варианта")
    elif item["type"] == "variant":
        brick = BRICKS[item["brick"]]
        v = brick["variants"][item["index"]]
        lines.append("")
        lines.append("Кирпич: %s (`%s`)" % (brick["title"], item["brick"]))
        lines.append("Предлагаю вариант %d из %d: %s"
                     % (item["index"] + 1, len(brick["variants"]), v["name"]))
        lines.append("  Совет: %s" % v["advice"])
        lines.append("  Когда: %s" % v["when"])
        lines.append("  Когда нельзя: %s" % v["not_when"])
        lines.append("  Карточка целиком: docs/cards/%s.md" % item["brick"])
        lines.append("  Материалы владельца: %s" % GITHUB_REPO)
        lines.append("Все варианты: " + "; ".join("%d %s" % (i+1, x["name"]) for i, x in enumerate(brick["variants"])))
        lines.append("Выбрать вариант: номер — утвердить этот, д — текущий, н — следующий, назад — предыдущий вопрос")
    elif item["type"] == "param":
        spec = item["spec"]
        lines.append("")
        lines.append("%s (диапазон дерева %s..%s %s)"
                     % (spec["question"], spec["min"], spec["max"], spec["unit"]))
        lines.append("Ответ: одна цифра, например «%s» или «%s %s». "
                     "«не знаю» заблокирует разработку."
                     % (spec["min"] if spec["min"] > 0 else 1,
                        spec["min"] if spec["min"] > 0 else 1, spec["unit"]))
    lines.append("(«назад» — предыдущий вопрос, «b» — страница темы из учебника (book))")
    return "\n".join(lines)


def _state_path(directory):
    return os.path.join(directory, "state.json")


def cmd_init(directory, title):
    if os.path.exists(_state_path(directory)):
        print("Проект уже есть: %s. Продолжай командой tz или возьми другую папку."
              % directory)
        return 1
    state = new_state(title)
    write_project(state, directory)
    print("Создан проект: %s" % directory)
    print("Дальше: python3 main.py tz %s" % directory)
    return 0


def cmd_tz(directory, answers_file=None):
    state = load_state(_state_path(directory))
    if answers_file:
        with open(answers_file, encoding="utf-8") as f:
            tokens = [ln.strip() for ln in f
                      if ln.strip() and not ln.strip().startswith("#")]
        try:
            run_answers(state, tokens)
        except AnswerError as e:
            write_project(state, directory)
            print("Ошибка в ответах: %s" % e)
            return 1
        write_project(state, directory)
        print(cmd_status_text(state, directory))
        return 0 if gate(state)[0] else 2
    while current(state) is not None:
        print(format_question(state))
        try:
            token = input("> ")
        except (EOFError, KeyboardInterrupt):
            write_project(state, directory)
            print("\nСохранено. Продолжить: python3 main.py tz %s" % directory)
            return 0
        if token.strip().lower() in ("b", "book", "у", "учебник", "тема", "помощь"):
            item = current(state)
            print("\n--- Страница темы из учебника/карточки ---")
            if item and item.get("type") == "variant":
                print(card_text(item["brick"], deep=True))
            else:
                print("Тема текущего пункта ТЗ: смотри docs/G474-REALITY-PROFILE.md и материалы владельца %s" % GITHUB_REPO)
            while True:
                print("\nНавигация по учебнику: номер темы, Enter — вернуться в то же место ТЗ")
                topics = sorted(BRICKS.items())
                for i, (bid, brick) in enumerate(topics, 1):
                    print("  %d. %s (%s)" % (i, brick["title"], bid))
                choice = input("Тема учебника> ").strip()
                if not choice:
                    break
                if choice.isdigit() and 1 <= int(choice) <= len(topics):
                    print(card_text(topics[int(choice)-1][0], deep=True))
                else:
                    print("Нет такой темы. Enter — вернуться в ТЗ.")
            continue
        try:
            answer(state, token)
        except AnswerError as e:
            print("Не принято: %s" % e)
            continue
        write_project(state, directory)
    print(cmd_status_text(state, directory))
    return 0 if gate(state)[0] else 2


def cmd_migrate(directory):
    state = load_state(_state_path(directory))
    missing = queue_missing_joint_decisions(state)
    write_project(state, directory)
    if not missing:
        print("Миграция не нужна: решения стыков уже есть в ТЗ.")
        print(cmd_status_text(state, directory))
        return 0 if gate(state)[0] else 2
    print("В старое ТЗ добавлены только новые вопросы: %s" % ", ".join(missing))
    print("Ответь на них: python3 main.py tz %s" % directory)
    return 0


def cmd_status_text(state, directory):
    ok, reasons = gate(state)
    lines = ["Проект: %s (%s)" % (state["title"], directory),
             "Путь: %s" % (" → ".join(p["label"] for p in state["path"]) or "—"),
             "Кирпичей: %d, утверждено: %d, цифр ТЗ: %d, вопросов осталось: %d"
             % (len(state["bricks"]),
                sum(1 for r in state["bricks"].values() if r["approved"] is not None),
                len(state["params"]), len(state["queue"])),
             "Ворота перед разработкой: %s" % ("ОТКРЫТЫ" if ok else "ЗАКРЫТЫ")]
    for r in reasons:
        lines.append("  - %s" % r)
    for w in realism_warnings(state):
        lines.append("  ! Реалистичность: %s" % w)
    if ok:
        lines.append("Файлы: TZ.md, RESULT.md, MODEL-PACKET.md, firmware/")
    return "\n".join(lines)


def model_defaults(model):
    """Бюджет ответа по размеру модели: время не лечит обрезанный вывод."""
    name = model.lower()
    if ":3b" in name or ":7b" in name:
        return 6144, 2048
    return 4096, 1024


def cmd_run_model(directory, model="qwen2.5-coder:14b", predict=None, ctx=None):
    import json, urllib.request
    default_ctx, default_predict = model_defaults(model)
    ctx = ctx or default_ctx
    predict = predict or default_predict
    packet = open(os.path.join(directory, "MODEL-PACKET.md"), encoding="utf-8").read()
    critical = """КРИТИЧНО, ПРОВЕРКА ОТКЛОНИТ ОТВЕТ БЕЗ ЭТОГО:
1. Все комментарии в коде только по-русски и объясняют назначение, входы, выходы,
   безопасное состояние и почему так. Английский комментарий запрещён.
2. Первый блок кода Config/config.h начинается русским комментарием назначения файла.
3. Перед каждой функцией русский комментарий. Объявления и приведения типов объясняй в скобках.
4. Placeholder, TODO, Additional tests и пустые функции запрещены.

"""
    prompt = critical + packet + """

Задача модели: напиши проект только на C, не Python.
Не повторяй ТЗ, утверждённые кирпичи, стыки, введение и план. Начни сразу с дерева файлов.
До первого блока кода максимум 15 строк. Бюджет ответа трать на код и тесты, не на пересказ пакета.
Обязательно: каждый файл отдельным заголовком ### App/имя.c и блоком кода;
Config/config.h только один, App/config.h запрещён; Board/board_api.h и Board/board_stub.c;
расчёты CALC по краям; Config цифрами через #define точно по ключам ТЗ;
App состояниями, начальное состояние OFF/INIT/IDLE, не RUN;
логика настоящая: переходы IDLE->RUN по подтверждению, RUN->FAULT по аварии, FAULT только явный сброс;
host-тесты кодом C минимум с 8 assert, не описанием словами и без «Добавьте».
Комментируй по-русски как получится, назначение и опасные места важнее количества.
Рабочая логика, компиляция и тесты важнее плотности комментариев. Входы, выходы,
безопасное состояние и почему так; объявления и приведения типов объясняй в скобках;
стандартные и HAL-функции подписывай рядом. Английские заглушки вида // Enable PWM не считаются комментариями.
Запрещены Placeholder, TODO, Additional tests, «Добавьте», пустые тела и пустые ветки.
Команда/авария/питание не константы return 0/1. FAULT не переходит напрямую в RUN.
Watchdog не останавливать. Board-заглушка обязана
возвращать безопасное значение и в комментарии говорить, что реализовать по мануалу платы.
Не пиши, что всё реализовано, если есть заглушки или непроверенное железо.
Расчёты CALC не пересчитывай единицы выдуманно: 1 Гц = 1 Hz, 200000 Гц = 200000 Hz.
Драйвер конкретного МК не пиши. Не выдумывай пины, регистры и даташиты.
Все блоки кода закрой. Если места мало, сокращай пояснения, а не код и тесты.
Повтор критичного: комментарии только русские и объясняющие; английский комментарий = отклонение."""
    data = json.dumps({
        "model": model,
        "prompt": prompt,
        "stream": True,
        "options": {"num_ctx": ctx, "num_predict": predict},
    }).encode()
    req = urllib.request.Request(
        "http://127.0.0.1:11434/api/generate",
        data=data,
        headers={"Content-Type": "application/json"},
    )
    out = ""
    meta = {"model": model, "num_ctx": ctx, "num_predict": predict,
            "done_reason": "running", "chars": 0}
    meta_path = os.path.join(directory, "MODEL-RUN.json")
    with open(meta_path, "w", encoding="utf-8") as meta_file:
        json.dump(meta, meta_file, ensure_ascii=False, indent=2)
    print("Модель работает потоком: ctx=%d, predict=%d..." % (ctx, predict))
    output_path = os.path.join(directory, "MODEL-OUTPUT.md")
    interrupted = False
    try:
        with open(output_path, "w", encoding="utf-8") as output_file:
            with urllib.request.urlopen(req, timeout=1800) as response:
                for line in response:
                    if not line.strip():
                        continue
                    item = json.loads(line.decode())
                    chunk = item.get("response", "")
                    out += chunk
                    output_file.write(chunk)
                    output_file.flush()
                    print(chunk, end="", flush=True)
                    if item.get("done"):
                        meta["done_reason"] = item.get("done_reason")
                        meta["eval_count"] = item.get("eval_count")
                        meta["prompt_eval_count"] = item.get("prompt_eval_count")
    except KeyboardInterrupt:
        interrupted = True
        meta["done_reason"] = "interrupted"
        print("\nОстановлено владельцем. Частичный ответ сохранён в MODEL-OUTPUT.md.")
    meta["chars"] = len(out)
    with open(os.path.join(directory, "MODEL-RUN.json"), "w", encoding="utf-8") as meta_file:
        json.dump(meta, meta_file, ensure_ascii=False, indent=2)
    print("\nМодель написала MODEL-OUTPUT.md, символов: %d, причина остановки: %s"
          % (len(out), meta.get("done_reason") or "не сообщена"))
    if meta.get("done_reason") == "length":
        print("ВНИМАНИЕ: ответ обрезан лимитом токенов, а не закончен моделью.")
    return 130 if interrupted else 0


def model_errors(text, meta=None, state=None, compile_check=False):
    import re
    errs = []
    if re.search(r'BOARD_PIN_\w+\s+\d+', text):
        errs.append("пины числами: заменить на BOARD_PIN_UNASSIGNED")
    if re.search(r'\b(PA|PB|PC|PD|PE|PF|PG)\d+\b|GPIO\d+', text):
        errs.append("конкретные пины МК выдуманы")
    if re.search(r'\b(TIM|ADC|USART|SPI|I2C)\d+->', text):
        errs.append("регистры конкретного МК в App/Board заглушках")
    if text.count('```') % 2:
        errs.append("незакрытый блок кода: вывод обрезан")
    if meta and meta.get("done_reason") == "length":
        errs.append("ответ обрезан лимитом токенов: увеличить --predict или резать пакет")
    if meta and meta.get("done_reason") in ("interrupted", "running"):
        errs.append("прогон остановлен владельцем или не завершён: ответ частичный")
    if re.search(r'```\s*python\b|\bclass\s+App\b|\bdef\s+\w+\s*\(', text, re.I):
        errs.append("код не на C: Python вместо C-проекта")
    first_code = text.find('```')
    if first_code > 2500 or "Утверждённые кирпичи" in text[:first_code if first_code >= 0 else len(text)]:
        errs.append("модель пересказала пакет вместо кода: начать сразу с дерева файлов")
    if re.search(r'void\s+app_(init|loop)\s*\([^)]*\)\s*\{\s*(//[^\n]*\s*)?\}', text):
        errs.append("пустые app_init/app_loop: логика состояниями не написана")
    if re.search(r'\bPlaceholder\b|\bTODO\b|Additional tests', text, re.I):
        errs.append("заглушки Placeholder/TODO/Additional tests вместо логики и тестов")
    empty_bodies = re.findall(
        r'\b\w+\s+\w+\s*\([^;{}]*\)\s*\{\s*(?://[^\n]*\n\s*)*\}',
        text)
    if len(empty_bodies) >= 3:
        errs.append("много пустых тел функций: скелет без логики")
    cyrillic_comments = re.findall(r'//[^\n]*[А-Яа-яЁё]', text)
    cyrillic_comments += re.findall(r'/\*.*?\*/', text, re.S)
    function_defs = re.findall(r'^\s*(?:static\s+)?\w[\w\s\*]*\b\w+\s*\([^;{}]*\)\s*\{', text, re.M)
    cyrillic_comments = [c for c in cyrillic_comments if re.search(r"[А-Яа-яЁё]", c)]
    if len(cyrillic_comments) < max(5, len(function_defs) // 2):
        errs.append("нет русских комментариев: назначение, входы, выходы, безопасное состояние, почему")
    if re.search(r'\b(u?int(8|16|32|64)_t)\b', text) and 'stdint.h' not in text:
        errs.append("типы uint*_t без #include <stdint.h>")
    if re.search(r'everything is implemented|всё реализовано|все реализовано', text, re.I) and \
            re.search(r'Placeholder|BOARD_PIN_UNASSIGNED', text):
        errs.append("ложное заявление о полной реализации при заглушках")
    for path in ("App/", "Config/", "Board/", "Tests/"):
        if path not in text:
            errs.append("нет файлового раздела %s" % path)
    if not re.search(r'\b\w+\.[ch]\b', text):
        errs.append("нет файлов .c/.h: структура не доведена до кода")
    if "#define" not in text:
        errs.append("нет Config цифрами через #define")
    if "BOARD_PIN_UNASSIGNED" not in text:
        errs.append("нет Board-заглушек BOARD_PIN_UNASSIGNED")
    if not re.search(r'\btest_\w+\.c\b', text) or "assert" not in text:
        errs.append("host-тесты не кодом C с assert")
    if re.search(r'(state|состояние)\s*=\s*[\'"]RUN[\'"]|current_state\s*=\s*STATE_RUN', text, re.I):
        errs.append("начальное состояние RUN: старт должен быть OFF/INIT/IDLE")
    if re.search(r'case\s+RUN\s*:.*?if\s*\([^)]*(power_good|питание[^)]*хорош)', text, re.S | re.I) and 'FAULT' in text:
        errs.append("проверить условие аварии в RUN: FAULT при хорошем условии")
    for left, right in re.findall(
            r'CALC[^\n=]*=\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:Гц|Hz)\s*=\s*([0-9]+(?:[.,][0-9]+)?)\s*(?:Гц|Hz)',
            text, re.I):
        if float(left.replace(",", ".")) != float(right.replace(",", ".")):
            errs.append("CALC частоты врёт: Гц и Hz одна единица, множитель выдуман")
            break
    if "STATE" not in text.upper() and "состояни" not in text.lower():
        errs.append("нет логики состояниями")
    files, duplicates = modelcheck.extract_files(text)
    for dup in duplicates:
        errs.append("дубль файла/заголовка: %s" % dup)
    # Старый тест формы без файлов не должен маскировать настоящий ответ:
    # если модель обещала файлы, проверяем извлечённый проект целиком.
    if files or "App/" in text:
        errs.extend(modelcheck.semantic_errors(text, files, state))
    if compile_check:
        errs.extend(modelcheck.compile_errors(files))
    # Один и тот же косяк не печатать пять раз.
    unique = _dedupe_errors(errs)
    return unique

def cmd_validate_model(directory):
    import json
    text = open(os.path.join(directory, "MODEL-OUTPUT.md"), encoding="utf-8").read()
    meta = None
    meta_path = os.path.join(directory, "MODEL-RUN.json")
    if os.path.exists(meta_path):
        try:
            meta = json.load(open(meta_path, encoding="utf-8"))
        except (OSError, ValueError):
            meta = None
    state = None
    if os.path.exists(_state_path(directory)):
        try:
            state = load_state(_state_path(directory))
        except Exception:
            state = None
    errs = model_errors(text, meta, state=state, compile_check=True)
    if errs:
        print("ВАЛИДАТОР: ОТКЛОНИТЬ")
        for e in errs: print("-",e)
        repair = "# Исправить только эти места" + chr(10) + chr(10) + chr(10).join("- " + e for e in errs) + chr(10)
        open(os.path.join(directory, "REPAIR-PACKET.md"), "w", encoding="utf-8").write(repair)

        print("Пакет исправления: REPAIR-PACKET.md")
        return 2
    print("ВАЛИДАТОР: принят только как host-скелет: компиляция и host-тесты прошли, железо не проверено")
    return 0


def _fmt_num(value):
    if float(value) == int(float(value)):
        return str(int(float(value)))
    return ("%g" % float(value))


CONTRACT_BRICKS = {
    "state_machine", "pwm_output", "diagnostics", "storage", "digital_input",
}


def system_model_files(state):
    """Config и Board задаёт система, а не слабая модель.

    Цифры ТЗ и безопасные заглушки нельзя доверять переписыванию моделью:
    она уже теряла кирпичи, дублировала config.h и выдумывала вызовы платы.
    Модель пишет App-модули и тесты внутри этого контракта.
    """
    cfg = ["/* Назначение: цифры ТЗ одним местом для App и тестов.",
           "   Входы: утверждённое дерево ТЗ. Выходы: #define для логики.",
           "   Безопасное состояние: значения вне ТЗ здесь не появляются.",
           "   Почему: модель не переписывает нормы и не округляет их молча. */",
           "#ifndef CONFIG_H", "#define CONFIG_H", ""]
    for key, rec in state.get("params", {}).items():
        cfg.append("/* CALC %s = %s %s; %s */" % (
            key, _fmt_num(rec["value"]), rec["unit"], rec["question"]))
        cfg.append("#define %s (%s)" % (key.upper(), _fmt_num(rec["value"])))
    params = state.get("params", {})
    if "pwm_freq_min_hz" in params and "pwm_freq_max_hz" in params:
        fmin = float(params["pwm_freq_min_hz"]["value"])
        fmax = float(params["pwm_freq_max_hz"]["value"])
        if fmin > 0 and fmax > 0:
            cfg.append("/* CALC pwm_period_max_s = 1 / %s = %g с */" % (_fmt_num(fmin), 1.0 / fmin))
            cfg.append("/* CALC pwm_period_min_s = 1 / %s = %g с */" % (_fmt_num(fmax), 1.0 / fmax))
    cfg += ["", "#endif", ""]

    bricks = [bid for bid, rec in state.get("bricks", {}).items()
              if rec.get("approved") is not None]
    board = ["/* Назначение: контракт платы без драйвера конкретного МК.",
             "   Входы: команды App. Выходы: valid-признаки и безопасные значения.",
             "   Безопасное состояние: выходы запрещены, недостоверный вход не разрешает RUN.",
             "   Почему: пины и регистры пишет человек по мануалу платы, не модель. */",
             "#ifndef BOARD_API_H", "#define BOARD_API_H", "",
             "#include <stdbool.h>", "#include <stddef.h>", "#include <stdint.h>", "",
             "#define BOARD_PIN_UNASSIGNED (-1)"]
    pins = []
    for bid in bricks:
        pins += BRICKS[bid].get("pins", [])
    for pin in sorted(set(pins)):
        board.append("#define %s BOARD_PIN_UNASSIGNED" % pin)
    board += ["",
              "/* Назначение: привести плату в безопасное состояние до App. */",
              "void board_init_safe(void);",
              "/* Назначение: запретить все выходы при аварии/reset. */",
              "void board_outputs_safe(void);",
              "/* Выход: true только при достоверном питании; почему: без питания RUN запрещён. */",
              "bool board_power_good(void);"]
    if "pwm_output" in bricks:
        board += ["/* Входы: частота Гц, скважность %, enable. Выход: false при неназначенной плате. */",
                  "bool board_pwm_apply(uint32_t frequency_hz, uint8_t duty_percent, bool enable);"]
    if "digital_input" in bricks:
        board += ["/* Выход: уровень через указатель; возврат false означает недостоверный вход. */",
                  "bool board_digital_input_read(bool *level);"]
    if "watchdog_safety" in bricks:
        board += ["/* Назначение: кормить watchdog только из живого главного цикла после проверок. */",
                  "void board_watchdog_kick(void);"]
    if "hmi" in bricks:
        board += ["/* Входы: код состояния и авария. Почему: авария видна без меню. */",
                  "void board_hmi_show(uint8_t state_code, bool fault);"]
    if "storage" in bricks:
        board += ["/* Входы: буфер и длина. Выход: false при отсутствии/битости хранилища. */",
                  "bool board_storage_read(uint8_t *data, size_t length);",
                  "bool board_storage_write(const uint8_t *data, size_t length);"]
    if "adc_sensor" in bricks:
        board += ["/* Выход: сырое значение через указатель; false означает недостоверный датчик. */",
                  "bool board_adc_read(uint8_t channel, int32_t *value);"]
    if "encoder" in bricks:
        board += ["/* Выход: счёт через указатель; false означает потерю достоверности счёта. */",
                  "bool board_encoder_read(int32_t *count);"]
    for bid in bricks:
        if bid in ("relay_output", "motor_output", "heater_output"):
            board += ["/* Входы: enable и значение; безопасное состояние enable=false. */",
                      "bool board_%s_apply(bool enable, int32_t value);" % bid]
        if bid in ("uart", "can", "i2c_spi", "radio_link"):
            board += ["/* Входы: буфер и длина; выход false при тайм-ауте/недостоверной связи. */",
                      "bool board_%s_transfer(const uint8_t *data, size_t length);" % bid]
    board += ["", "#endif", ""]

    stub = ["/* Назначение: безопасные заглушки платы для host-тестов.",
            "   Входы: команды App. Выходы: false/безопасное состояние.",
            "   Безопасное состояние: ничего не включается без настоящей платы.",
            "   Почему: человек реализует функции по мануалу, модель пины не выдумывает. */",
            '#include "board_api.h"', "",
            "static bool board_safe_requested;",
            "static uint32_t board_watchdog_kicks;",
            "static uint8_t board_last_state_code;",
            "/* Назначение: до App выходы уже безопасны. */",
            "void board_init_safe(void) { board_outputs_safe(); }",
            "/* Назначение: заглушка ничего не включает; настоящая плата запрещает драйверы. */",
            "void board_outputs_safe(void) { board_safe_requested = true; }",
            "/* Выход: false, потому что host-заглушка не доказывает питание. */",
            "bool board_power_good(void) { return false; }"]
    if "pwm_output" in bricks:
        stub += ["/* Входы игнорируются заглушкой; выход false запрещает считать PWM включённым. */",
                 "bool board_pwm_apply(uint32_t frequency_hz, uint8_t duty_percent, bool enable)",
                 "{ (void)frequency_hz; (void)duty_percent; (void)enable; return false; }"]
    if "digital_input" in bricks:
        stub += ["/* Выход: false означает недостоверный вход, уровень не выдумывается. */",
                 "bool board_digital_input_read(bool *level) { (void)level; return false; }"]
    if "watchdog_safety" in bricks:
        stub += ["/* Назначение: host-заглушка; на плате кормить только после проверок цикла. */",
                 "void board_watchdog_kick(void) { board_watchdog_kicks++; }"]
    if "hmi" in bricks:
        stub += ["/* Входы игнорируются host-заглушкой; авария в App при этом не теряется. */",
                 "void board_hmi_show(uint8_t state_code, bool fault) { board_last_state_code = fault ? 255u : state_code; }"]
    if "storage" in bricks:
        stub += ["/* Выход: false, битые/отсутствующие настройки не применяются. */",
                 "bool board_storage_read(uint8_t *data, size_t length) { (void)data; (void)length; return false; }",
                 "bool board_storage_write(const uint8_t *data, size_t length) { (void)data; (void)length; return false; }"]
    if "adc_sensor" in bricks:
        stub += ["/* Выход: false означает недостоверный датчик. */",
                 "bool board_adc_read(uint8_t channel, int32_t *value) { (void)channel; (void)value; return false; }"]
    if "encoder" in bricks:
        stub += ["/* Выход: false означает недостоверный счёт. */",
                 "bool board_encoder_read(int32_t *count) { (void)count; return false; }"]
    for bid in bricks:
        if bid in ("relay_output", "motor_output", "heater_output"):
            stub += ["/* Выход: false, выход не считается включённым. */",
                     "bool board_%s_apply(bool enable, int32_t value) { (void)enable; (void)value; return false; }" % bid]
        if bid in ("uart", "can", "i2c_spi", "radio_link"):
            stub += ["/* Выход: false при отсутствии настоящей связи. */",
                     "bool board_%s_transfer(const uint8_t *data, size_t length) { (void)data; (void)length; return false; }" % bid]
    stub.append("")
    files = {"Config/config.h": "\n".join(cfg),
             "Board/board_api.h": "\n".join(board),
             "Board/board_stub.c": "\n".join(stub)}
    if "state_machine" in bricks:
        # Контракт состояний задаёт система. Живой прогон показал: если
        # заголовок пишет слабая модель, она выдумывает command=0x01/0x02,
        # теряет reset/confirm/now_ms, а исходник потом нельзя честно
        # проверить. Модель заполняет переходы, интерфейс не изобретает.
        files["App/state_machine.h"] = """/* Назначение: контракт конечного автомата приложения.
   Входы: достоверность, питание, явные start/stop/confirm/reset, авария, время.
   Выходы: текущее состояние и разрешение выхода.
   Безопасное состояние: OFF/FAULT, output_enabled=false.
   Почему: интерфейс задаёт система, модель не выдумывает коды команд. */
#ifndef STATE_MACHINE_H
#define STATE_MACHINE_H

#include <stdbool.h>
#include <stdint.h>

typedef enum {
    STATE_OFF = 0,
    STATE_IDLE,
    STATE_CONFIRM,
    STATE_RUN,
    STATE_FAULT
} state_machine_state_t;

typedef struct {
    uint32_t now_ms;       /* системное время millis, переполнение допустимо */
    bool valid;            /* все обязательные входы достоверны и свежи */
    bool power_good;       /* питание в норме по плате */
    bool command_valid;    /* команда свежая, а не старая/битая */
    bool start_request;    /* явный запрос запуска */
    bool stop_request;     /* явный запрос остановки */
    bool confirm;          /* отдельное подтверждение запуска */
    bool reset_request;    /* явный сброс аварии владельцем */
    bool fault;            /* авария от защиты/диагностики */
} state_machine_inputs_t;

typedef struct {
    state_machine_state_t state;
    bool output_enabled;   /* true только в STATE_RUN при живых входах */
} state_machine_outputs_t;

/* Назначение: сброс автомата в STATE_OFF, выход запрещён. */
void state_machine_init(void);

/* Назначение: один шаг автомата по текущему состоянию и входам. */
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs);

/* Назначение: текущее состояние для App и host-тестов. */
state_machine_state_t state_machine_get_state(void);

#endif
"""
    if "pwm_output" in bricks:
        files["App/pwm_output.h"] = """/* Назначение: контракт PWM-логики до платы.
   Входы: частота, скважность, enable и valid. Выходы: применённая команда.
   Безопасное состояние: enabled=false, скважность не считается включённой.
   Почему: пределы и valid проверяет App, таймер и пины остаются платой. */
#ifndef PWM_OUTPUT_H
#define PWM_OUTPUT_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    uint32_t frequency_hz; /* частота из ТЗ, Гц */
    uint8_t duty_percent;  /* скважность 0..100 процентов */
    bool enabled;          /* явное разрешение выхода */
    bool valid;            /* команда свежая и достоверная */
} pwm_output_command_t;

/* Назначение: сброс PWM-логики в запрещённое состояние. */
void pwm_output_init(void);
/* Назначение: ограничить частоту краями PWM_FREQ_MIN_HZ/PWM_FREQ_MAX_HZ из Config. */
uint32_t pwm_output_clamp_frequency(uint32_t frequency_hz);
/* Назначение: ограничить скважность диапазоном 0..100 процентов. */
uint8_t pwm_output_clamp_duty(uint8_t duty_percent);
/* Назначение: проверить и применить команду; false при недостоверной/вне пределов/плата отказала. */
bool pwm_output_apply(pwm_output_command_t command);
/* Назначение: true только после успешного применения включённой команды платой. */
bool pwm_output_is_enabled(void);

#endif
"""
    if "diagnostics" in bricks:
        files["App/diagnostics.h"] = """/* Назначение: контракт журнала диагностики.
   Входы: код события и системное время. Выходы: счётчик, последнее событие, авария.
   Безопасное состояние: код 0 означает отсутствие активной аварии.
   Почему: App не лезет в static-журнал и не выдумывает API диагностики. */
#ifndef DIAGNOSTICS_H
#define DIAGNOSTICS_H

#include <stdbool.h>
#include <stdint.h>

#define DIAGNOSTICS_CODE_OK (0u)

/* Назначение: очистить журнал и активную аварию. */
void diagnostics_init(void);
/* Назначение: записать событие; код 0 не считается аварией. */
void diagnostics_record(uint16_t code, uint32_t now_ms);
/* Назначение: общее число записанных событий после init/clear, без переполнения в ноль. */
uint32_t diagnostics_count(void);
/* Назначение: код последнего события или DIAGNOSTICS_CODE_OK. */
uint16_t diagnostics_last_code(void);
/* Назначение: время последнего события или 0 после init/clear. */
uint32_t diagnostics_last_time_ms(void);
/* Назначение: true, если последнее событие является аварией с ненулевым кодом. */
bool diagnostics_has_fault(void);
/* Назначение: явно очистить журнал после сброса аварии владельцем. */
void diagnostics_clear(void);

#endif
"""
    if "storage" in bricks:
        files["App/storage.h"] = """/* Назначение: контракт хранения записи с CRC.
   Входы: байты записи и ожидаемая CRC. Выходы: valid только после проверки.
   Безопасное состояние: битая/отсутствующая запись не применяется.
   Почему: формат настроек проекта не выдумывается, проверяется целостность. */
#ifndef STORAGE_H
#define STORAGE_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* Назначение: CRC-16/CCITT-FALSE, poly=0x1021, init=0xFFFF, без отражения. */
uint16_t storage_crc16(const uint8_t *data, size_t length);
/* Назначение: true только для непустой записи с совпадающей CRC. */
bool storage_record_valid(const uint8_t *data, size_t length, uint16_t expected_crc);
/* Назначение: сохранить непустую запись через плату; false при отказе платы. */
bool storage_save(const uint8_t *data, size_t length);
/* Назначение: прочитать запись через плату и применить только при совпадающей CRC. */
bool storage_load(uint8_t *data, size_t length, uint16_t expected_crc);

#endif
"""
    if "digital_input" in bricks:
        files["App/digital_input.h"] = """/* Назначение: контракт дискретного входа с антидребезгом.
   Входы: сырой уровень, valid, время millis и время антидребезга.
   Выходы: стабильный уровень, valid и признак изменения.
   Безопасное состояние: недостоверный вход не меняет стабильный уровень.
   Почему: дребезг и потеря входа не должны выглядеть командой владельца. */
#ifndef DIGITAL_INPUT_H
#define DIGITAL_INPUT_H

#include <stdbool.h>
#include <stdint.h>

typedef struct {
    bool valid;   /* вход достоверен в этом обновлении */
    bool level;   /* последний стабильный уровень */
    bool changed; /* стабильный уровень изменился именно сейчас */
} digital_input_result_t;

/* Назначение: задать начальный стабильный уровень до первого обновления. */
void digital_input_init(bool initial_level);
/* Назначение: один шаг антидребезга; кандидат должен держаться debounce_ms. */
digital_input_result_t digital_input_update(bool raw_level, bool valid,
                                            uint32_t now_ms,
                                            uint32_t debounce_ms);

#endif
"""
    if "state_machine" in bricks:
        pwm_fields = ""
        if "pwm_output" in bricks:
            pwm_fields = """    uint32_t pwm_frequency_hz; /* команда из сохранённых настроек вызывающего, Гц */
    uint8_t pwm_duty_percent;  /* команда из сохранённых настроек вызывающего, 0..100 */
"""
        diagnostic_codes = ""
        if "diagnostics" in bricks:
            diagnostic_codes = """
#define APP_DIAGNOSTIC_STATE_CHANGE (1u)
#define APP_DIAGNOSTIC_FAULT (2u)
#define APP_DIAGNOSTIC_RESET (3u)
"""
        files["App/app.h"] = """/* Назначение: контракт интеграции приложения.
   Входы: достоверность, питание, явные команды, авария и время.
   Выходы: состояние и разрешение выхода; это не доказательство работы платы.
   Безопасное состояние: OFF/FAULT, output_enabled=false.
   Почему: App связывает кирпичи, но интерфейс задаёт система. */
#ifndef APP_H
#define APP_H

#include <stdbool.h>
#include <stdint.h>
#include "state_machine.h"
%s
typedef struct {
    uint32_t now_ms;
    bool valid;
    bool power_good;
    bool command_valid;
    bool start_request;
    bool stop_request;
    bool confirm;
    bool reset_request;
    bool fault;
%s} app_inputs_t;

typedef struct {
    state_machine_state_t state;
    bool output_enabled; /* true только в RUN после успешного применения выхода */
    bool fault;          /* true в STATE_FAULT, при входной аварии или отказе выхода */
} app_outputs_t;

/* Назначение: сброс приложения и кирпичей в безопасное состояние. */
void app_init(void);
/* Назначение: один шаг приложения по входам владельца и защиты. */
app_outputs_t app_update(app_inputs_t inputs);
/* Назначение: текущее состояние для HMI и host-тестов. */
state_machine_state_t app_get_state(void);

#endif
""" % (diagnostic_codes, pwm_fields)
    return files


def model_file_plan(state):
    bricks = [bid for bid, rec in state.get("bricks", {}).items()
              if rec.get("approved") is not None]
    bricks.sort(key=lambda bid: (bid != "state_machine", bid))
    plan = []
    for bid in bricks:
        if bid not in CONTRACT_BRICKS:
            plan.append({"path": "App/%s.h" % bid, "brick": bid, "kind": "header"})
        plan.append({"path": "App/%s.c" % bid, "brick": bid, "kind": "source"})
    if "state_machine" not in bricks:
        plan.append({"path": "App/app.h", "brick": None, "kind": "app_header"})
    plan.append({"path": "App/app.c", "brick": None, "kind": "app_source"})
    plan.append({"path": "Tests/test_app.c", "brick": None, "kind": "tests"})
    return plan


def _strip_code_fence(text):
    """Код файла: первый fenced block где угодно, проза вокруг отбрасывается."""
    fenced = modelcheck.extract_first_code_block(text)
    if fenced is not None:
        return fenced
    return text.strip() + "\n"


def _strip_outer_fence(text):
    """Архитектура: снять только внешнюю обёртку, внутренний markdown сохранить."""
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        return "\n".join(lines).strip() + "\n"
    return stripped + "\n"


def ollama_generate(prompt, model, ctx, predict):
    import json, urllib.request
    data = json.dumps({"model": model, "prompt": prompt, "stream": True,
                       "options": {"num_ctx": ctx, "num_predict": predict}}).encode()
    req = urllib.request.Request("http://127.0.0.1:11434/api/generate", data=data,
                                 headers={"Content-Type": "application/json"})
    out = ""
    meta = {"done_reason": None}
    with urllib.request.urlopen(req, timeout=1800) as response:
        for line in response:
            if not line.strip():
                continue
            item = json.loads(line.decode())
            chunk = item.get("response", "")
            out += chunk
            print(chunk, end="", flush=True)
            if item.get("done"):
                meta["done_reason"] = item.get("done_reason")
                meta["eval_count"] = item.get("eval_count")
                meta["prompt_eval_count"] = item.get("prompt_eval_count")
    print()
    return out, meta


def _syntax_errors(path, code, known_files):
    import shutil, subprocess, tempfile
    compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not compiler:
        return ["нет gcc/clang/cc для проверки файла"]
    files = dict(known_files)
    files[path] = code
    with tempfile.TemporaryDirectory(prefix="mktree-one-") as tmp:
        for rel, text in files.items():
            full = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(text)
        includes = ["-I", tmp]
        for section in ("App", "Config", "Board", "Tests"):
            includes += ["-I", os.path.join(tmp, section)]
        target = os.path.join(tmp, path)
        cmd = [compiler, "-std=c11", "-Wall", "-Wextra",
               "-Werror=implicit-function-declaration",
               "-Werror=unused-variable", "-Werror=unused-but-set-variable",
               "-fsyntax-only"] + includes
        if path.endswith(".h"):
            cmd += ["-x", "c", target]
        else:
            cmd += [target]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=60)
        if proc.returncode:
            tail = "\n".join(proc.stdout.strip().splitlines()[-10:])
            return ["[compile] синтаксис/типы файла не компилируются:\n" + tail]
    return []


def _behavior_test_source(path, accepted=None):
    """Системный поведенческий тест одного файла, а не тест модели о себе."""
    common = r'''
#include <stdio.h>
#include <string.h>
static int failures;
#define CHECK(cond, msg) do { if (!(cond)) { \
    printf("FAIL %s\n", msg); failures++; } } while (0)
'''
    base = os.path.basename(path)
    if base == "state_machine.c":
        return common + r'''
#include "state_machine.h"
static state_machine_inputs_t good(void) {
    state_machine_inputs_t in = {0};
    in.valid = true; in.power_good = true; in.command_valid = true;
    return in;
}
int main(void) {
    state_machine_inputs_t in = good();
    state_machine_outputs_t out = {STATE_FAULT, true};
    state_machine_init();
    CHECK(state_machine_get_state() == STATE_OFF, "init: ожидался OFF");
    in.valid = false;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_OFF && !out.output_enabled,
          "OFF без valid: ожидались OFF и запрещённый выход");
    in = good();
    state_machine_update(in, &out);
    CHECK(out.state == STATE_IDLE && !out.output_enabled,
          "OFF с valid/power: ожидался IDLE без выхода");
    in.start_request = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_CONFIRM && !out.output_enabled,
          "IDLE+start: ожидался CONFIRM, не RUN");
    state_machine_update(in, &out);
    CHECK(out.state == STATE_CONFIRM && !out.output_enabled,
          "CONFIRM без confirm: ожидалось удержание CONFIRM");
    in.confirm = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_RUN && out.output_enabled,
          "CONFIRM+confirm: ожидались RUN и разрешённый выход");
    in.stop_request = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_IDLE && !out.output_enabled,
          "RUN+stop: ожидались IDLE и запрещённый выход");
    in.stop_request = false; in.confirm = false;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_CONFIRM && !out.output_enabled,
          "IDLE+start после stop: ожидался CONFIRM");
    in.fault = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_FAULT && !out.output_enabled,
          "CONFIRM+fault: ожидались FAULT и запрещённый выход");
    in.fault = false; in.confirm = true; in.start_request = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_FAULT && !out.output_enabled,
          "FAULT без reset: ожидалось удержание FAULT");
    in.reset_request = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_OFF && !out.output_enabled,
          "FAULT+reset: ожидался OFF, не RUN/IDLE");
    in = good();
    state_machine_update(in, &out);
    in.start_request = true;
    state_machine_update(in, &out);
    in.confirm = true;
    state_machine_update(in, &out);
    CHECK(out.state == STATE_RUN && out.output_enabled,
          "повторный запуск: ожидался RUN перед проверкой init");
    state_machine_init();
    CHECK(state_machine_get_state() == STATE_OFF,
          "init после RUN: ожидался сброс в OFF");
    return failures ? 1 : 0;
}
'''
    if base == "pwm_output.c":
        return common + r'''
#include "config.h"
#include "pwm_output.h"
extern int board_pwm_calls;
extern uint32_t board_pwm_last_frequency_hz;
extern uint8_t board_pwm_last_duty_percent;
extern bool board_pwm_last_enable;
extern bool board_pwm_result;
int main(void) {
    pwm_output_command_t cmd = {PWM_FREQ_MIN_HZ, 50, true, true};
    board_pwm_result = true;
    pwm_output_init();
    CHECK(!pwm_output_is_enabled(), "init: PWM должен быть запрещён");
    CHECK(pwm_output_clamp_frequency(0) == PWM_FREQ_MIN_HZ,
          "частота ниже минимума: ожидался PWM_FREQ_MIN_HZ");
    CHECK(pwm_output_clamp_frequency(PWM_FREQ_MAX_HZ + 1u) == PWM_FREQ_MAX_HZ,
          "частота выше максимума: ожидался PWM_FREQ_MAX_HZ");
    CHECK(pwm_output_clamp_duty(0) == 0, "скважность 0: ожидался 0");
    CHECK(pwm_output_clamp_duty(100) == 100, "скважность 100: ожидался 100");
    CHECK(pwm_output_clamp_duty(255) == 100,
          "скважность выше 100: ожидалось ограничение 100");
    cmd.valid = false;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled(),
          "недостоверная команда: ожидались отказ и запрещённый PWM");
    cmd.valid = true; cmd.frequency_hz = PWM_FREQ_MAX_HZ + 1u;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled(),
          "частота вне ТЗ: ожидались отказ и запрещённый PWM");
    cmd.frequency_hz = PWM_FREQ_MIN_HZ; cmd.duty_percent = 101;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled(),
          "скважность вне 0..100: ожидались отказ и запрещённый PWM");
    cmd.duty_percent = 50; cmd.enabled = false;
    CHECK(pwm_output_apply(cmd) && !pwm_output_is_enabled() &&
          board_pwm_calls > 0 && !board_pwm_last_enable,
          "явное отключение: ожидались успех, запрещённый PWM и вызов платы disable");
    cmd.enabled = true;
    CHECK(pwm_output_apply(cmd) && pwm_output_is_enabled() &&
          board_pwm_last_enable &&
          board_pwm_last_frequency_hz == PWM_FREQ_MIN_HZ &&
          board_pwm_last_duty_percent == 50,
          "включение: ожидались успех, enabled и параметры на плате");
    cmd.frequency_hz = PWM_FREQ_MAX_HZ; cmd.duty_percent = 25;
    CHECK(pwm_output_apply(cmd) && pwm_output_is_enabled() &&
          board_pwm_last_enable &&
          board_pwm_last_frequency_hz == PWM_FREQ_MAX_HZ &&
          board_pwm_last_duty_percent == 25,
          "изменение при enabled: плата должна получить новые частоту и скважность");
    cmd.valid = false;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled() &&
          !board_pwm_last_enable,
          "invalid после enable: PWM и плата должны отключиться");
    cmd.valid = true; cmd.enabled = true;
    cmd.frequency_hz = PWM_FREQ_MIN_HZ; cmd.duty_percent = 50;
    CHECK(pwm_output_apply(cmd) && pwm_output_is_enabled(),
          "повторное включение перед out-of-range: ожидался enabled");
    cmd.frequency_hz = PWM_FREQ_MAX_HZ + 1u;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled() &&
          !board_pwm_last_enable,
          "частота вне ТЗ после enable: PWM и плата должны отключиться");
    cmd.frequency_hz = PWM_FREQ_MIN_HZ;
    CHECK(pwm_output_apply(cmd) && pwm_output_is_enabled(),
          "повторное включение перед duty out-of-range: ожидался enabled");
    cmd.duty_percent = 101;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled() &&
          !board_pwm_last_enable,
          "скважность вне 0..100 после enable: PWM и плата должны отключиться");
    cmd.duty_percent = 50; board_pwm_result = false;
    CHECK(!pwm_output_apply(cmd) && !pwm_output_is_enabled(),
          "плата отказала при включении: PWM не должен считаться включённым");
    board_pwm_result = true;
    CHECK(pwm_output_apply(cmd) && pwm_output_is_enabled(),
          "плата снова принимает: ожидался enabled");
    cmd.enabled = false;
    CHECK(pwm_output_apply(cmd) && !pwm_output_is_enabled() &&
          !board_pwm_last_enable,
          "явное отключение после enable: плата должна получить disable");
    return failures ? 1 : 0;
}
'''
    if base == "diagnostics.c":
        return common + r'''
#include "diagnostics.h"
int main(void) {
    diagnostics_init();
    CHECK(diagnostics_count() == 0 && !diagnostics_has_fault(),
          "init: ожидались пустой журнал и нет аварии");
    diagnostics_record(DIAGNOSTICS_CODE_OK, 10);
    CHECK(diagnostics_count() == 1 && diagnostics_last_code() == 0 &&
          diagnostics_last_time_ms() == 10 && !diagnostics_has_fault(),
          "код 0: ожидалась запись без аварии");
    diagnostics_record(42, 25);
    CHECK(diagnostics_count() == 2 && diagnostics_last_code() == 42 &&
          diagnostics_last_time_ms() == 25 && diagnostics_has_fault(),
          "код 42: ожидались авария, код и время последнего события");
    diagnostics_clear();
    CHECK(diagnostics_count() == 0 && diagnostics_last_code() == 0 &&
          diagnostics_last_time_ms() == 0 && !diagnostics_has_fault(),
          "clear: ожидались пустой журнал и нет аварии");
    return failures ? 1 : 0;
}
'''
    if base == "storage.c":
        return common + r'''
#include "storage.h"
int main(void) {
    const uint8_t data[] = "123456789";
    uint8_t buf[9] = {0};
    uint16_t crc = storage_crc16(data, 9);
    CHECK(crc == 0x29B1u, "CRC-16/CCITT-FALSE для 123456789: ожидалась 0x29B1");
    CHECK(storage_record_valid(data, 9, crc),
          "целая запись: ожидался valid");
    CHECK(!storage_record_valid(data, 9, (uint16_t)(crc ^ 1u)),
          "битая CRC: ожидался отказ");
    CHECK(!storage_record_valid(NULL, 0, crc),
          "пустая запись: ожидался отказ");
    CHECK(!storage_save(NULL, 0), "сохранение пустой записи: ожидался отказ");
    CHECK(!storage_load(buf, sizeof(buf), crc),
          "host-плата без хранилища: ожидался отказ загрузки");
    return failures ? 1 : 0;
}
'''
    if base == "digital_input.c":
        return common + r'''
#include "digital_input.h"
int main(void) {
    digital_input_result_t r;
    digital_input_init(false);
    r = digital_input_update(true, true, 100, 20);
    CHECK(r.valid && !r.level && !r.changed,
          "первый фронт: дребезг не должен менять уровень сразу");
    r = digital_input_update(false, true, 110, 20);
    CHECK(r.valid && !r.level && !r.changed,
          "возврат до debounce: уровень должен остаться прежним");
    r = digital_input_update(true, true, 120, 20);
    for (uint32_t t = 121; t < 140; t++) {
        r = digital_input_update(true, true, t, 20);
        CHECK(r.valid && !r.level && !r.changed,
              "частые вызовы кандидата: таймер debounce не должен сбрасываться");
    }
    CHECK(r.valid && !r.level && !r.changed,
          "кандидат короче debounce: уровень должен остаться прежним");
    r = digital_input_update(true, true, 140, 20);
    CHECK(r.valid && r.level && r.changed,
          "кандидат выдержал debounce: ожидались новый уровень и changed");
    r = digital_input_update(false, false, 200, 20);
    CHECK(!r.valid && r.level && !r.changed,
          "недостоверный вход: уровень не меняется, valid=false");
    r = digital_input_update(false, true, 210, 0);
    CHECK(r.valid && !r.level && r.changed,
          "debounce=0: ожидалось немедленное изменение");
    return failures ? 1 : 0;
}
'''
    if base == "app.c":
        accepted = accepted or {}
        has_pwm = "App/pwm_output.h" in accepted
        has_diagnostics = "App/diagnostics.h" in accepted
        has_hmi = "board_hmi_show" in accepted.get("Board/board_api.h", "")
        includes = '#include "app.h"\n'
        if has_pwm:
            includes += '#include "config.h"\n#include "pwm_output.h"\n'
            includes += ("extern int board_pwm_calls;\n"
                         "extern uint32_t board_pwm_last_frequency_hz;\n"
                         "extern uint8_t board_pwm_last_duty_percent;\n"
                         "extern bool board_pwm_last_enable;\n"
                         "extern bool board_pwm_result;\n"
                         "extern int board_outputs_safe_calls;\n")
        if has_diagnostics:
            includes += '#include "diagnostics.h"\n'
        if has_hmi:
            includes += ("extern int board_hmi_calls;\n"
                         "extern uint8_t board_hmi_last_state_code;\n"
                         "extern bool board_hmi_last_fault;\n")
        pwm_setup = ""
        if has_pwm:
            pwm_setup = ("    in.pwm_frequency_hz = PWM_FREQ_MIN_HZ;\n"
                         "    in.pwm_duty_percent = 50;\n")
        diag_decl = "    uint32_t diag_before = 0;\n" if has_diagnostics else ""
        diag_init = ""
        if has_diagnostics:
            diag_init = ('    CHECK(diagnostics_count() == 0,\n'
                         '          "app init: diagnostics должен быть очищен");\n')
        diag_idle = ""
        if has_diagnostics:
            diag_idle = ('    diag_before = diagnostics_count();\n'
                         '    out = app_update(in);\n'
                         '    CHECK(diagnostics_count() == diag_before,\n'
                         '          "app IDLE повторно: diagnostics без дубля каждый вызов");\n')
        pwm_off = ""
        if has_pwm:
            pwm_off = ('    CHECK(!board_pwm_last_enable && !pwm_output_is_enabled(),\n'
                       '          "app вне RUN: PWM должен быть отключён на плате");\n')
        pwm_run = ""
        if has_pwm:
            pwm_run = ('    CHECK(board_pwm_last_enable && pwm_output_is_enabled() &&\n'
                       '          board_pwm_last_frequency_hz == PWM_FREQ_MIN_HZ &&\n'
                       '          board_pwm_last_duty_percent == 50,\n'
                       '          "app RUN: PWM должен примениться с входами частоты и скважности");\n'
                       '    in.pwm_duty_percent = 25;\n'
                       '    out = app_update(in);\n'
                       '    CHECK(out.state == STATE_RUN && out.output_enabled &&\n'
                       '          board_pwm_last_enable && board_pwm_last_duty_percent == 25,\n'
                       '          "app RUN изменение скважности: плата должна получить новое значение");\n'
                       '    in.pwm_duty_percent = 50;\n')
        diag_run = ""
        if has_diagnostics:
            diag_run = ('    diag_before = diagnostics_count();\n'
                        '    out = app_update(in);\n'
                        '    CHECK(diagnostics_count() == diag_before,\n'
                        '          "app RUN повторно: diagnostics без дубля каждый вызов");\n')
        hmi_run = ""
        if has_hmi:
            hmi_run = ('    CHECK(board_hmi_calls > 0 && !board_hmi_last_fault,\n'
                       '          "app RUN: HMI должна показывать состояние без аварии");\n')
        board_failure = ""
        if has_pwm:
            board_failure = ('    board_pwm_result = false;\n'
                             '    out = app_update(in);\n'
                             '    CHECK(out.state == STATE_RUN && !out.output_enabled && out.fault,\n'
                             '          "app отказ платы PWM: output_enabled=false и fault=true");\n'
                             '    board_pwm_result = true;\n'
                             '    out = app_update(in);\n'
                             '    CHECK(out.state == STATE_RUN && out.output_enabled && !out.fault,\n'
                             '          "app плата снова принимает PWM: выход снова разрешён");\n')
        diag_fault = ""
        if has_diagnostics:
            diag_fault = ('    diag_before = diagnostics_count();\n')
        diag_fault_check = ""
        if has_diagnostics:
            diag_fault_check = ('    CHECK(diagnostics_count() == diag_before + 1 &&\n'
                                '          diagnostics_last_code() == APP_DIAGNOSTIC_FAULT,\n'
                                '          "app fault: diagnostics пишет App ровно одно событие аварии");\n'
                                '    diag_before = diagnostics_count();\n')
        diag_fault_repeat = ""
        if has_diagnostics:
            diag_fault_repeat = ('    CHECK(diagnostics_count() == diag_before,\n'
                                 '          "app FAULT повторно: diagnostics без дубля аварии");\n'
                                 '    diag_before = diagnostics_count();\n')
        diag_reset_check = ""
        if has_diagnostics:
            diag_reset_check = ('    CHECK(diagnostics_count() == diag_before + 1 &&\n'
                                '          diagnostics_last_code() == APP_DIAGNOSTIC_RESET,\n'
                                '          "app reset: diagnostics пишет App ровно одно событие reset");\n')
        hmi_fault = ""
        if has_hmi:
            hmi_fault = ('    CHECK(board_hmi_calls > 0 && board_hmi_last_fault,\n'
                         '          "app fault: HMI должна показывать аварию");\n')
        body = r'''
static app_inputs_t good(void) {
    app_inputs_t in = {0};
    in.valid = true; in.power_good = true; in.command_valid = true;
__PWM_SETUP__    return in;
}
int main(void) {
    app_inputs_t in = good();
    app_outputs_t out;
__DIAG_DECL____PWM_RESULT__    app_init();
    CHECK(app_get_state() == STATE_OFF, "app init: ожидался OFF");
__DIAG_INIT__    in.valid = false;
    out = app_update(in);
    CHECK(out.state == STATE_OFF && !out.output_enabled,
          "app без valid: ожидались OFF и запрещённый выход");
__PWM_OFF__    in = good();
    out = app_update(in);
    CHECK(out.state == STATE_IDLE && !out.output_enabled,
          "app с valid/power: ожидался IDLE без выхода");
__PWM_OFF____DIAG_IDLE__    in.start_request = true;
    out = app_update(in);
    CHECK(out.state == STATE_CONFIRM && !out.output_enabled,
          "app start: ожидался CONFIRM, не RUN");
__PWM_OFF__    in.confirm = true;
    out = app_update(in);
    CHECK(out.state == STATE_RUN && out.output_enabled && !out.fault,
          "app confirm: ожидались RUN, разрешённый выход и нет аварии");
__PWM_RUN____DIAG_RUN____HMI_RUN____BOARD_FAILURE____DIAG_FAULT__    in.fault = true;
    out = app_update(in);
    CHECK(out.state == STATE_FAULT && !out.output_enabled && out.fault,
          "app fault: ожидались FAULT, запрещённый выход и fault=true");
__PWM_OFF____DIAG_FAULT_CHECK____HMI_FAULT__    in.fault = false;
    out = app_update(in);
    CHECK(out.state == STATE_FAULT && !out.output_enabled,
          "app FAULT без reset: ожидалось удержание FAULT");
__PWM_OFF____DIAG_FAULT_REPEAT__    in.reset_request = true;
    out = app_update(in);
    CHECK(out.state == STATE_OFF && !out.output_enabled,
          "app reset: ожидался OFF, не RUN/IDLE");
__PWM_OFF____DIAG_RESET_CHECK__    return failures ? 1 : 0;
}
'''
        body = (body.replace("__PWM_SETUP__", pwm_setup)
                    .replace("__DIAG_DECL__", diag_decl)
                    .replace("__PWM_RESULT__",
                             "    board_pwm_result = true;\n" if has_pwm else "")
                    .replace("__DIAG_INIT__", diag_init)
                    .replace("__PWM_OFF__", pwm_off)
                    .replace("__DIAG_IDLE__", diag_idle)
                    .replace("__PWM_RUN__", pwm_run)
                    .replace("__DIAG_RUN__", diag_run)
                    .replace("__HMI_RUN__", hmi_run)
                    .replace("__BOARD_FAILURE__", board_failure)
                    .replace("__DIAG_FAULT__", diag_fault)
                    .replace("__DIAG_FAULT_CHECK__", diag_fault_check)
                    .replace("__HMI_FAULT__", hmi_fault)
                    .replace("__DIAG_FAULT_REPEAT__", diag_fault_repeat)
                    .replace("__DIAG_RESET_CHECK__", diag_reset_check))
        return common + includes + body
    return None


def _recording_board_stub():
    """Записывающая плата для behavior-тестов PWM/App вместо host-заглушки."""
    return r'''
#include "board_api.h"
int board_init_safe_calls;
int board_outputs_safe_calls;
int board_pwm_calls;
uint32_t board_pwm_last_frequency_hz;
uint8_t board_pwm_last_duty_percent;
bool board_pwm_last_enable;
bool board_pwm_result = true;
int board_hmi_calls;
uint8_t board_hmi_last_state_code;
bool board_hmi_last_fault;
void board_init_safe(void) { board_init_safe_calls++; board_outputs_safe(); }
void board_outputs_safe(void) {
    board_outputs_safe_calls++;
    board_pwm_last_enable = false;
}
bool board_power_good(void) { return true; }
bool board_pwm_apply(uint32_t frequency_hz, uint8_t duty_percent, bool enable) {
    board_pwm_calls++;
    board_pwm_last_frequency_hz = frequency_hz;
    board_pwm_last_duty_percent = duty_percent;
    board_pwm_last_enable = enable;
    return board_pwm_result;
}
bool board_digital_input_read(bool *level) {
    if (level) *level = false;
    return true;
}
void board_watchdog_kick(void) {}
void board_hmi_show(uint8_t state_code, bool fault) {
    board_hmi_calls++;
    board_hmi_last_state_code = state_code;
    board_hmi_last_fault = fault;
}
bool board_storage_read(uint8_t *data, size_t length) {
    (void)data; (void)length; return false;
}
bool board_storage_write(const uint8_t *data, size_t length) {
    (void)data; (void)length; return false;
}
bool board_adc_read(uint8_t channel, int32_t *value) {
    (void)channel; if (value) *value = 0; return true;
}
bool board_encoder_read(int32_t *count) {
    if (count) *count = 0;
    return true;
}
bool board_relay_output_apply(bool enable, int32_t value) {
    (void)enable; (void)value; return true;
}
bool board_motor_output_apply(bool enable, int32_t value) {
    (void)enable; (void)value; return true;
}
bool board_heater_output_apply(bool enable, int32_t value) {
    (void)enable; (void)value; return true;
}
bool board_uart_transfer(const uint8_t *data, size_t length) {
    (void)data; (void)length; return true;
}
bool board_can_transfer(const uint8_t *data, size_t length) {
    (void)data; (void)length; return true;
}
bool board_i2c_spi_transfer(const uint8_t *data, size_t length) {
    (void)data; (void)length; return true;
}
bool board_radio_link_transfer(const uint8_t *data, size_t length) {
    (void)data; (void)length; return true;
}
'''



def _reference_dependency_sources(accepted):
    """Правильные зависимости только для оценки App/app.c.

    Реальные выбранные state/pwm/diagnostics могут быть дефектны; их дефекты
    подписываются на своих файлах и в общей проверке проекта. Для app.c
    подставляем системные эталоны по наличию контрактных заголовков, чтобы
    не наказывать интеграцию за чужие ошибки и не маскировать её собственные.
    """
    accepted = accepted or {}
    refs = {}
    if "App/state_machine.h" in accepted:
        refs["App/state_machine.c"] = r'''
#include "state_machine.h"
static state_machine_state_t current_state = STATE_OFF;
void state_machine_init(void) { current_state = STATE_OFF; }
state_machine_state_t state_machine_get_state(void) { return current_state; }
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs) {
    bool ready = inputs.valid && inputs.power_good &&
                 inputs.command_valid && !inputs.fault;
    switch (current_state) {
        case STATE_OFF:
            if (ready) current_state = STATE_IDLE;
            break;
        case STATE_IDLE:
            if (!ready) current_state = STATE_FAULT;
            else if (inputs.start_request && !inputs.stop_request)
                current_state = STATE_CONFIRM;
            break;
        case STATE_CONFIRM:
            if (!ready) current_state = STATE_FAULT;
            else if (inputs.stop_request) current_state = STATE_IDLE;
            else if (inputs.confirm) current_state = STATE_RUN;
            break;
        case STATE_RUN:
            if (!ready) current_state = STATE_FAULT;
            else if (inputs.stop_request) current_state = STATE_IDLE;
            break;
        case STATE_FAULT:
            if (inputs.reset_request && inputs.valid && inputs.power_good &&
                !inputs.fault)
                current_state = STATE_OFF;
            break;
    }
    outputs->state = current_state;
    outputs->output_enabled = (current_state == STATE_RUN);
}
'''
    if "App/pwm_output.h" in accepted:
        refs["App/pwm_output.c"] = r'''
#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
#ifndef PWM_FREQ_MIN_HZ
#define PWM_FREQ_MIN_HZ (1)
#endif
#ifndef PWM_FREQ_MAX_HZ
#define PWM_FREQ_MAX_HZ (200000)
#endif
static bool enabled_state;
void pwm_output_init(void) { enabled_state = false; }
uint32_t pwm_output_clamp_frequency(uint32_t frequency_hz) {
    if (frequency_hz < PWM_FREQ_MIN_HZ) return PWM_FREQ_MIN_HZ;
    if (frequency_hz > PWM_FREQ_MAX_HZ) return PWM_FREQ_MAX_HZ;
    return frequency_hz;
}
uint8_t pwm_output_clamp_duty(uint8_t duty_percent) {
    return duty_percent > 100 ? 100 : duty_percent;
}
bool pwm_output_apply(pwm_output_command_t command) {
    if (!command.valid || command.frequency_hz < PWM_FREQ_MIN_HZ ||
        command.frequency_hz > PWM_FREQ_MAX_HZ || command.duty_percent > 100) {
        enabled_state = false;
        (void)board_pwm_apply(command.frequency_hz, command.duty_percent, false);
        return false;
    }
    if (!command.enabled) {
        enabled_state = false;
        (void)board_pwm_apply(command.frequency_hz, command.duty_percent, false);
        return true;
    }
    enabled_state = board_pwm_apply(command.frequency_hz,
                                    command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
'''
    if "App/diagnostics.h" in accepted:
        refs["App/diagnostics.c"] = r'''
#include "diagnostics.h"
static uint32_t count_state;
static uint16_t last_code_state;
static uint32_t last_time_state;
void diagnostics_init(void) { diagnostics_clear(); }
void diagnostics_record(uint16_t code, uint32_t now_ms) {
    if (count_state != UINT32_MAX) count_state++;
    last_code_state = code;
    last_time_state = now_ms;
}
uint32_t diagnostics_count(void) { return count_state; }
uint16_t diagnostics_last_code(void) { return last_code_state; }
uint32_t diagnostics_last_time_ms(void) { return last_time_state; }
bool diagnostics_has_fault(void) {
    return last_code_state != DIAGNOSTICS_CODE_OK;
}
void diagnostics_clear(void) {
    count_state = 0;
    last_code_state = DIAGNOSTICS_CODE_OK;
    last_time_state = 0;
}
'''
    return refs

def _behavior_errors(path, code, accepted):
    """Скомпилировать файл с системным тестом поведения и запустить его."""
    import shutil, subprocess, tempfile
    source = _behavior_test_source(path, accepted)
    if source is None:
        return []
    if os.path.basename(path) == "pwm_output.c":
        config = accepted.get("Config/config.h", "")
        if "PWM_FREQ_MIN_HZ" not in config or "PWM_FREQ_MAX_HZ" not in config:
            return ["PWM: в Config нет PWM_FREQ_MIN_HZ/PWM_FREQ_MAX_HZ для поведенческого теста"]
    compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not compiler:
        return ["нет gcc/clang/cc для поведенческого теста файла"]
    files = dict(accepted)
    files[path] = code
    sources = [path]
    if os.path.basename(path) == "app.c":
        # Только оценка app.c: зависимости эталонные, реальные файлы проекта
        # не меняются и общая host-проверка по-прежнему честно падает.
        for rel, text in _reference_dependency_sources(accepted).items():
            files[rel] = text
            if rel not in sources:
                sources.append(rel)
    if os.path.basename(path) in ("pwm_output.c", "app.c") and \
            "Board/board_api.h" in files:
        files["Board/recording_stub.c"] = _recording_board_stub()
        sources.append("Board/recording_stub.c")
    elif "Board/board_stub.c" in files:
        sources.append("Board/board_stub.c")
    # Прочие App/*.c в оценку app.c не тянем: контракт App знает только
    # state/pwm/diagnostics и Board/HMI; чужие дефекты не её вина.
    with tempfile.TemporaryDirectory(prefix="mktree-behavior-") as tmp:
        for rel, text in files.items():
            full = os.path.join(tmp, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(text)
        test_path = os.path.join(tmp, "Tests", "behavior_test.c")
        os.makedirs(os.path.dirname(test_path), exist_ok=True)
        with open(test_path, "w", encoding="utf-8") as f:
            f.write(source)
        includes = ["-I", tmp]
        for section in ("App", "Config", "Board", "Tests"):
            includes += ["-I", os.path.join(tmp, section)]
        binary = os.path.join(tmp, "behavior_test")
        cmd = [compiler, "-std=c11", "-Wall", "-Wextra",
               "-Werror=implicit-function-declaration",
               "-Werror=return-type"] + includes + \
              [os.path.join(tmp, rel) for rel in sources] + [test_path, "-o", binary]
        proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=60)
        if proc.returncode:
            tail = "\n".join(proc.stdout.strip().splitlines()[-12:])
            return ["[behavior-compile] поведенческий тест файла не компилируется:\n" + tail]
        proc = subprocess.run([binary], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=10)
        if proc.returncode:
            lines = [line for line in proc.stdout.strip().splitlines() if line.strip()]
            return ["[behavior] поведенческий тест файла упал: " +
                    "; ".join(_dedupe_fail_lines(lines))]
    return []


def _candidate_errors(path, code, accepted, planned):
    """Собрать все недостатки варианта: форма, синтаксис и поведение."""
    errors = list(modelcheck.file_errors(path, code, planned))
    syntax = _syntax_errors(path, code, accepted)
    errors += [err for err in syntax if err not in errors]
    # Если файл не компилируется, поведенческая компиляция повторит ту же
    # причину и удвоит штраф без новой информации.
    if not syntax:
        errors += [err for err in _behavior_errors(path, code, accepted)
                   if err not in errors]
    return _dedupe_errors(errors)


def _error_category(error):
    """Явный код ошибки важнее хвоста компилятора и случайных слов в нём."""
    text = str(error)
    first = text.splitlines()[0].lower() if text.splitlines() else ""
    if first.startswith(("[compile]", "[behavior-compile]", "[host-compile]")):
        return "compile"
    if first.startswith(("[behavior]", "[host-test]")):
        return "behavior"
    if first.startswith("[broken]"):
        return "broken"
    if any(mark in first for mark in (
            "не компилируются", "не компилируется", "компиляция",
            "синтаксис/типы", "нет gcc/clang/cc")):
        return "compile"
    if any(mark in first for mark in (
            "поведенческий тест файла упал", "host-тесты упали")):
        return "behavior"
    return None



def _fail_messages(text):
    """Уникальные FAIL из ошибки/вывода в исходном порядке, с числом повторов."""
    raw = str(text or "")
    messages = []
    for line in raw.splitlines():
        line = line.strip()
        if line.startswith("FAIL "):
            messages.append(line[5:].strip())
    if not messages and "FAIL " in raw:
        tail = raw.split("FAIL ", 1)[1]
        messages = [part.strip() for part in tail.split("; FAIL ")]
    counts = {}
    order = []
    for message in messages:
        message = re.sub(r"\s+×\d+$", "", message).strip()
        if not message:
            continue
        if message not in counts:
            counts[message] = 0
            order.append(message)
        counts[message] += 1
    return [(message, counts[message]) for message in order]


def _dedupe_fail_lines(lines):
    return ["FAIL %s%s" % (message, " ×%d" % count if count > 1 else "")
            for message, count in _fail_messages("\n".join(lines))]


def _dedupe_error(error):
    """Одна причина один раз; повторы FAIL помечаются ×N, порядок сохраняется."""
    text = str(error)
    failures = _fail_messages(text)
    if failures and ("FAIL " in text):
        prefix = text.split("FAIL ", 1)[0].rstrip()
        joined = "; ".join(
            "FAIL %s%s" % (message, " ×%d" % count if count > 1 else "")
            for message, count in failures)
        return (prefix + " " + joined).strip() if prefix else joined
    if "\n" in text:
        seen = set()
        lines = []
        for line in text.splitlines():
            if line in seen:
                continue
            seen.add(line)
            lines.append(line)
        return "\n".join(lines)
    return text


def _dedupe_errors(errors):
    result = []
    for error in errors or []:
        error = _dedupe_error(error)
        if error not in result:
            result.append(error)
    return result


def _behavior_failure_count(errors_or_candidate):
    """Число уникальных провалов поведения; старый state без поля допустим."""
    if isinstance(errors_or_candidate, dict):
        errors = errors_or_candidate.get("errors")
        if errors is None:
            try:
                return int(errors_or_candidate.get("behavior_failure_count", 0))
            except (TypeError, ValueError):
                return 0
    else:
        errors = errors_or_candidate
    total = 0
    for error in errors or []:
        if _error_category(error) != "behavior":
            continue
        failures = _fail_messages(error)
        total += len(failures) if failures else 1
    return total

def _defect_weight(error):
    """Цена недостатка: опасное дороже неработающего, мелочь почти ничего."""
    category = _error_category(error)
    if category in ("compile", "behavior", "broken"):
        return 50
    text = str(error).splitlines()[0].lower() if str(error).splitlines() else ""
    if "не использует обязательный контракт" in text:
        return 50
    dangerous = (
        "confirm->run без", "idle напрямую в run", "fault напрямую",
        "fault сбрасывается", "run не уходит в fault", "off сам уходит",
        "output_enabled не задаётся", "output_enabled задаётся не во всех",
        "остановка watchdog", "pwm исходник без проверки пределов",
        "pwm без проверки пределов", "storage без crc",
        "команда/авария/питание константой", "предикат",
        "безопасное состояние", "выход запрещён", "авария не режет",
        "fault держится")
    if any(mark in text for mark in dangerous):
        return 100
    if any(mark in text for mark in (
            "нет ветки", "не переходит", "не возвращается",
            "не уходит в idle", "не использует обязательный", "api",
            "ответ обрезан", "архитектура обрезана")):
        return 50
    if any(mark in text for mark in (
            "include", "вызывает board", "выдуманные коды", "рекурсия",
            "потерян", "не покрывает", "не решает стык", "не записала",
            "не расписала", "не использует главные цифры", "выдумывает пины",
            "switch по command", "переключается не по текущему",
            "outputs->state", "глобальный не static", "main вне tests",
            "заголовок без include guard", "тела функций")):
        return 20
    if any(mark in text for mark in (
            "пустые", "заглуш", "добавьте", "без частоты", "без антидребезга",
            "без kick", "тестов мало", "слишком короткая", "нет раздела",
            "нет извлечённых", "нет tests", "нет board")):
        return 5
    return 1


def _defects(errors):
    return [{"weight": _defect_weight(err), "text": err} for err in errors]


def _candidate_good_enough(errors):
    """Компилируется, поведение проходит, остались только неполнота/мелочи."""
    return all(_error_category(err) is None and _defect_weight(err) <= 5
               for err in errors)


def _candidate_key(candidate):
    defects = _defects(candidate["errors"])
    dangerous = sum(1 for d in defects if d["weight"] == 100)
    compile_broken = sum(1 for err in candidate["errors"]
                         if _error_category(err) == "compile")
    behavior_broken = sum(1 for err in candidate["errors"]
                          if _error_category(err) == "behavior")
    broken = sum(1 for d in defects if d["weight"] == 50)
    score = sum(d["weight"] for d in defects)
    # Штраф поведения остаётся 50, но 2 уникальных провала лучше 16:
    # иначе более поздняя попытка побеждала заведомо худший вариант.
    failure_count = _behavior_failure_count(candidate)
    return (dangerous, compile_broken, behavior_broken, failure_count,
            broken, score, -candidate.get("attempt", 0))


def _select_candidate(candidates):
    """Лучший вариант: опасное, компиляция, поведение и число его провалов."""
    return min(candidates, key=_candidate_key) if candidates else None

def _write_defects(root, file_state, final_errors=None):
    """Подписать недостатки выбранных вариантов и общий вердикт проекта."""
    lines = ["# Недостатки проекта", "",
             "Проект доводится до конца. Недостаток не останавливает генерацию,",
             "но опасный недостаток запрещает подключение к железу.", ""]
    total = dangerous = broken = 0
    for path in sorted(file_state):
        rec = file_state[path]
        if rec.get("status") == "accepted":
            continue
        # Веса пересчитываем текущим классификатором: старый state.json
        # не должен тащить штраф 1 за компиляцию или stale architecture.
        errors = _dedupe_errors(rec.get("errors", []))
        defects = _defects(errors) if errors else [
            {"weight": d.get("weight", 1), "text": _dedupe_error(d.get("text", ""))}
            for d in rec.get("defects", [])]
        if not defects:
            continue
        score = sum(d["weight"] for d in defects)
        total += score
        dangerous += sum(1 for d in defects if d["weight"] == 100)
        broken += sum(1 for d in defects if d["weight"] == 50)
        failure_count = _behavior_failure_count(errors if errors else rec)
        lines += ["## %s" % path,
                  "Выбран вариант: %s; попытка: %s; штраф: %d%s" % (
                      rec.get("selected_source", rec.get("status", "не указан")),
                      rec.get("selected_attempt", rec.get("attempts", "?")), score,
                      "; уникальных провалов поведения: %d" % failure_count
                      if failure_count else "")]
        lines += ["- [%d] %s" % (d["weight"], d["text"]) for d in defects]
        lines.append("")
    final_defects = _defects(_dedupe_errors(final_errors or []))
    if final_defects:
        lines += ["## Общая проверка проекта"]
        lines += ["- [%d] %s" % (d["weight"], d["text"]) for d in final_defects]
        lines.append("")
        total += sum(d["weight"] for d in final_defects)
        dangerous += sum(1 for d in final_defects if d["weight"] == 100)
        broken += sum(1 for d in final_defects if d["weight"] == 50)
    if dangerous:
        verdict = "Проект сделан, к железу нельзя: есть опасные недостатки."
    elif broken:
        verdict = "Проект сделан как основа: сначала исправить неработающие места."
    elif total:
        verdict = "Проект сделан: опасных и неработающих недостатков не найдено, мелочи подписаны выше."
    else:
        verdict = "Недостатков валидатор не нашёл. Железо всё равно проверяется стендом."
    lines += ["## Итог", verdict,
              "Суммарный штраф: %d; опасных: %d; неработающих: %d." % (total, dangerous, broken), ""]
    with open(os.path.join(root, "DEFECTS.md"), "w", encoding="utf-8") as f:
        f.write(chr(10).join(lines))
    return verdict, total, dangerous, broken



def _header_signatures(code):
    """Сжать принятый заголовок до типов и объявлений для малого пакета."""
    import re
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    code = re.sub(r"//[^\n]*", " ", code)
    lines = []
    brace_depth = 0
    previous = ""
    for line in code.splitlines():
        stripped = line.strip()
        keep = (
            brace_depth > 0 or
            stripped.startswith(("#include", "#define", "typedef", "struct", "enum", "}")) or
            stripped.endswith(";") or stripped.endswith("{") or
            previous.endswith((",", "(")) or
            ("(" in stripped and not stripped.startswith("#")))
        if keep and stripped:
            lines.append(line.rstrip())
        brace_depth += stripped.count("{") - stripped.count("}")
        if brace_depth < 0:
            brace_depth = 0
        if stripped:
            previous = stripped
    return "\n".join(lines)

def _architecture_slice(architecture, item):
    """Только строки текущего этапа: архитектура живёт в файле, не в контексте."""
    if not architecture:
        return ""
    keys = [item["path"], item.get("brick", "")]
    lines = architecture.splitlines()
    picked = []
    for line in lines:
        if any(key and key in line for key in keys) and line not in picked:
            picked.append(line)
    return "\n".join(picked)[:1200]


def _repair_contract_lines(item):
    """Точная таблица истинности контрактного файла вместо прозы.

    Таблица совпадает с системными behavior-тестами: слабая модель должна
    переписать условия, а не угадывать семантику по абзацу.
    """
    return {
        "state_machine": [
            "Таблица истинности: ready = valid && power_good && command_valid && !fault; "
            "output_enabled=true только в STATE_RUN, в остальных false.",
            "init -> STATE_OFF. OFF: ready -> IDLE; !ready -> OFF.",
            "IDLE: !ready -> FAULT; ready && start_request && !stop_request -> CONFIRM; иначе IDLE.",
            "CONFIRM: !ready -> FAULT; ready && stop_request -> IDLE; "
            "ready && confirm && !stop_request -> RUN; ready без confirm и stop -> CONFIRM (удержание).",
            "RUN: !ready -> FAULT; ready && stop_request -> IDLE; иначе RUN.",
            "FAULT: reset_request && valid && power_good && !fault -> OFF; иначе FAULT. "
            "FAULT напрямую в IDLE/RUN запрещён.",
            "outputs->state и outputs->output_enabled задавай только ПОСЛЕ switch: "
            "outputs->state = current_state; "
            "outputs->output_enabled = (current_state == STATE_RUN);",
            "API дословно: void state_machine_init(void); "
            "void state_machine_update(state_machine_inputs_t inputs, state_machine_outputs_t *outputs); "
            "state_machine_state_t state_machine_get_state(void); inputs по значению, не указатель, функции не static.",
            "Старт STATE_OFF, Board/HMI не вызывать, чужие заголовки не включать.",
        ],
        "pwm_output": [
            "Реализуй ровно init/clamp_frequency/clamp_duty/apply/is_enabled из заголовка.",
            "Таблица clamp: frequency < PWM_FREQ_MIN_HZ -> PWM_FREQ_MIN_HZ; "
            "frequency > PWM_FREQ_MAX_HZ -> PWM_FREQ_MAX_HZ; иначе frequency. "
            "duty > 100 -> 100; иначе duty.",
            "Таблица apply: !valid || frequency вне [PWM_FREQ_MIN_HZ..PWM_FREQ_MAX_HZ] || "
            "duty > 100 -> board_pwm_apply(..., false), return false, is_enabled=false "
            "(даже если PWM был включён; команду молча не ограничивать).",
            "valid && !enabled -> board_pwm_apply(..., false), return true, is_enabled=false.",
            "valid && enabled && частота/скважность в пределах -> каждый вызов "
            "board_pwm_apply(frequency_hz, duty_percent, true) с новыми значениями; "
            "return = результат платы; is_enabled = результат платы.",
            "init -> is_enabled=false. Изменение частоты/скважности при enabled "
            "применять каждый раз, не только по фронту enable.",
        ],
        "diagnostics": [
            "Реализуй ровно init/record/count/last_code/last_time_ms/has_fault/clear; "
            "код 0 записывается, но не авария; clear/init всё обнуляют.",
        ],
        "storage": [
            "Реализуй ровно crc16/record_valid/save/load; CRC-16/CCITT-FALSE "
            "poly=0x1021 init=0xFFFF, для 123456789 результат 0x29B1; NULL/length=0 false.",
        ],
        "digital_input": [
            "Реализуй ровно init/update. Таблица: init(initial) -> stable=initial, кандидата нет.",
            "!valid -> {valid=false, level=stable, changed=false}, кандидат сброшен, stable не меняется.",
            "valid && raw == stable -> {valid=true, level=stable, changed=false}, кандидат сброшен.",
            "valid && raw != stable, кандидата нет или кандидат другой -> candidate=raw, "
            "candidate_since=now_ms; при debounce_ms=0 сразу stable=raw, changed=true; "
            "иначе level=старый stable, changed=false.",
            "valid && raw == candidate при частых вызовах -> candidate_since НЕ сбрасывать; "
            "пока (uint32_t)(now_ms-candidate_since) < debounce_ms -> старый stable, changed=false; "
            "при >= debounce_ms -> stable=raw, changed=true, кандидат сброшен.",
        ],
    }.get(item.get("brick"), [])
def _app_file_prompt(state, accepted, errors=None):
    """Малый точный контракт интеграции App без всей архитектуры проекта."""
    bricks = [bid for bid, rec in state.get("bricks", {}).items()
              if rec.get("approved") is not None]
    has_pwm = "pwm_output" in bricks
    has_diagnostics = "diagnostics" in bricks
    has_hmi = "hmi" in bricks
    includes = ['#include "App/app.h"', '#include "App/state_machine.h"',
                '#include "Board/board_api.h"']
    if has_pwm:
        includes.append('#include "App/pwm_output.h"')
    if has_diagnostics:
        includes.append('#include "App/diagnostics.h"')
    lines = [
        "КРИТИЧНО: напиши только один файл App/app.c на C. Без markdown и пояснений после кода.",
        "Комментируй по-русски как получится; сначала компилируемая логика, потом комментарии.",
        "Include ровно эти, другими модулями не пользоваться: " + " ".join(includes),
        "Второй автомат не пиши. API и частоту не выдумывай.",
    ]
    if errors:
        lines.append("ПРЕДЫДУЩИЙ ВАРИАНТ ОТКЛОНЁН. Напиши заново, закрыв ошибки:")
        lines += ["- " + str(err).splitlines()[0] for err in _dedupe_errors(errors)]
    lines += [
        "app_init ровно по шагам: board_init_safe(); state_machine_init();",
    ]
    if has_pwm:
        lines.append("затем pwm_output_init();")
    if has_diagnostics:
        lines.append("затем diagnostics_init(); previous_fault=false. "
                     "previous_fault объяви static bool на уровне файла.")
    lines += [
        "app_update ровно по шагам:",
        "1) previous_state=state_machine_get_state() до update.",
        "2) state_machine_inputs_t sm заполни полями now_ms, valid, power_good, "
        "command_valid, start_request, stop_request, confirm, reset_request, fault из inputs.",
        "3) state_machine_outputs_t sm_out; state_machine_update(sm, &sm_out);",
        "4) fault = (sm_out.state == STATE_FAULT) || inputs.fault;",
    ]
    if has_pwm:
        lines += [
            "5) pwm_output_command_t command = {inputs.pwm_frequency_hz, "
            "inputs.pwm_duty_percent, sm_out.state == STATE_RUN && !fault, true};",
            "Частота и скважность уже пришли из сохранённых настроек вызывающего; "
            "константы частоты не подставляй.",
            "6) bool applied = pwm_output_apply(command); вне RUN enabled=false, "
            "то есть явное отключение каждый update.",
            "7) output_enabled = applied && sm_out.state == STATE_RUN && !fault && "
            "pwm_output_is_enabled(); если !applied, то output_enabled=false и fault=true.",
        ]
    else:
        lines.append("5) output_enabled = sm_out.state == STATE_RUN && !fault;")
    lines.append("8) если fault, вызови board_outputs_safe() после отключения выхода.")
    if has_hmi:
        lines.append("9) board_hmi_show((uint8_t)sm_out.state, fault);")
    if has_diagnostics:
        lines += [
            "10) diagnostics пишет только App и ровно одно событие за update: "
            "если previous_state == STATE_FAULT && sm_out.state == STATE_OFF, "
            "diagnostics_record(APP_DIAGNOSTIC_RESET, inputs.now_ms); "
            "иначе если fault && !previous_fault, "
            "diagnostics_record(APP_DIAGNOSTIC_FAULT, inputs.now_ms); "
            "иначе если sm_out.state != previous_state, "
            "diagnostics_record(APP_DIAGNOSTIC_STATE_CHANGE, inputs.now_ms).",
            "Затем previous_fault=fault. Повторный update без смены состояния и "
            "без новой аварии diagnostics не пишет.",
        ]
    lines += [
        "11) верни app_outputs_t {sm_out.state, output_enabled, fault}.",
        "app_get_state ровно: return state_machine_get_state();",
        "Прямой board_pwm_apply не вызывай: выход применяет только pwm_output_apply.",
        "Таблица App: OFF/IDLE/CONFIRM -> PWM disable, output_enabled=false; "
        "RUN и плата приняла PWM -> output_enabled=true, fault=false; "
        "RUN и плата отказала -> output_enabled=false, fault=true; "
        "fault/STATE_FAULT -> PWM disable + board_outputs_safe(), output_enabled=false.",
        "Diagnostics: повторный update без смены состояния и без новой аварии -> записи нет; "
        "новая авария -> одно APP_DIAGNOSTIC_FAULT; FAULT->OFF по reset -> одно "
        "APP_DIAGNOSTIC_RESET; другая смена состояния -> одно APP_DIAGNOSTIC_STATE_CHANGE.",
    ]
    header_rels = ["App/app.h", "App/state_machine.h"]
    if has_pwm:
        header_rels.append("App/pwm_output.h")
    if has_diagnostics:
        header_rels.append("App/diagnostics.h")
    for rel in header_rels:
        if rel in accepted:
            lines += ["", "--- Заголовок %s ---" % rel,
                      _header_signatures(accepted[rel]).strip()]
    board = accepted.get("Board/board_api.h", "")
    board_lines = [line.strip() for line in board.splitlines()
                   if any(name in line for name in (
                       "board_init_safe", "board_outputs_safe", "board_hmi_show"))]
    if board_lines:
        lines += ["", "--- Board API, только нужные объявления ---"] + board_lines
    return "\n".join(lines)


def _file_prompt(state, item, accepted, planned, errors=None, previous=None,
                 architecture=None):
    path = item["path"]
    if item["kind"] == "app_source" and "App/app.h" in accepted:
        return _app_file_prompt(state, accepted, errors)
    lines = ["КРИТИЧНО: напиши только один файл %s на C. Без markdown, без дерева файлов, без пересказа ТЗ." % path,
             "Комментируй по-русски как получится: назначение файла/функции и опасные места важнее количества.",
             "Не жертвуй рабочей логикой ради комментариев: сначала компилируемый код и поведение, потом пояснения.",
             "Placeholder/TODO/«Добавьте»/пустые функции запрещены.",
             "Не выдумывай пины, регистры, даташиты и функции платы вне заголовков пакета.",
             "Типы из системного заголовка не переопределяй typedef-ом в исходнике: только #include заголовка и функции.",
             "Команда, авария, питание и valid приходят входами/параметрами, а не константой return 0/1.",
             "FAULT никогда не переходит напрямую в RUN: только явный сброс в OFF/IDLE и новое подтверждение.",
             "Watchdog не останавливать. Watchdog кормить только после проверок живого цикла.",
             ""]
    contract_lines = _repair_contract_lines(item)
    if item["kind"] == "source" and contract_lines:
        # Контрактный исходник малым пакетом с первой попытки: большой пакет
        # на 10k символов заставляет 7B терять одно условие за раз.
        # Предыдущий файл не вкладываем, иначе модель копирует ошибки.
        if errors:
            lines += ["ПРЕДЫДУЩИЙ ВАРИАНТ ОТКЛОНЁН. Не копируй его: напиши файл заново, "
                      "закрыв именно эти ошибки:"]
            lines += ["- " + e for e in _dedupe_errors(errors)]
        lines += contract_lines
        if item["brick"]:
            brick = BRICKS[item["brick"]]
            lines += ["Правило МК: %s" % brick["mcu_rule"],
                      "Безопасное состояние: %s" % brick["safe"]]
        lines += ["Цифры ТЗ: " + ", ".join(
            "%s=%s %s" % (k, _fmt_num(v["value"]), v["unit"])
            for k, v in state.get("params", {}).items()),
            "Include только заголовки из пакета запланированным путём, например \"App/%s.h\"."
            % item["brick"]]
        # Срез архитектуры в контрактный файл не кладём: список соседних
        # модулей заставляет 7B включать чужие заголовки и вызывать их.
        own_header = "App/%s.h" % item["brick"] if item["brick"] else None
        header_rels = {
            "state_machine": (own_header,),
            "diagnostics": (own_header,),
            "digital_input": (own_header,),
            "pwm_output": (own_header, "Config/config.h", "Board/board_api.h"),
            "storage": (own_header, "Board/board_api.h"),
        }.get(item["brick"], (own_header, "Config/config.h", "Board/board_api.h"))
        lines.append("Включай только заголовки из пакета ниже; другие модули не включать и не вызывать.")
        for rel in header_rels:
            if rel and rel in accepted:
                shown = _header_signatures(accepted[rel])
                lines += ["", "--- Заголовок %s (типы и объявления) ---" % rel,
                          shown.strip()]
        return "\n".join(lines)
    lines.append("Проект: %s" % state["title"])
    lines.append("Решения стыков ТЗ: источник команды PWM=%s; автор diagnostics=%s" % (
        choice_of(state, "pwm_command_source") or "не решено",
        choice_of(state, "diagnostics_writer") or "не решено"))
    lines.append("Цифры ТЗ уже в Config/config.h: " + ", ".join(
        "%s=%s %s" % (k, _fmt_num(v["value"]), v["unit"])
        for k, v in state.get("params", {}).items()))
    if item["brick"]:
        bid = item["brick"]
        brick = BRICKS[bid]
        variant = brick["variants"][state["bricks"][bid]["approved"]]
        lines += ["Кирпич: %s (%s), утверждённый вариант: %s" % (bid, brick["title"], variant["name"]),
                  "Входы/выходы кирпича: %s" % brick["io"],
                  "Правило МК: %s" % brick["mcu_rule"],
                  "Запрещено: %s" % brick["forbidden"],
                  "Безопасное состояние: %s" % brick["safe"],
                  "Тесты кирпича: %s" % "; ".join(brick["tests"])]
    if item["kind"] == "header":
        lines.append("Заголовок: include guard, типы и объявления; тел функций нет. API малый и проверяемый тестами.")
    elif item["kind"] == "source":
        own = path.rsplit("/", 1)[-1].replace(".c", ".h")
        lines.append("Исходник: первая строка #include \"App/%s\"; затем \"Config/config.h\"/\"Board/board_api.h\" при необходимости; логика настоящая, пределы из Config." % own)
        if item["brick"] == "state_machine":
            lines += [
                "Заголовок App/state_machine.h задала система: используй только state_machine_inputs_t/state_machine_outputs_t из него, коды command=0x01/0x02 не выдумывай.",
                "Таблица переходов обязательна: OFF->IDLE только valid && power_good && command_valid && !fault; IDLE->CONFIRM только start_request при тех же условиях; CONFIRM->RUN только confirm при тех же условиях и без stop_request; CONFIRM без confirm удерживается, при stop_request -> IDLE, при fault || !valid || !power_good || !command_valid -> FAULT; RUN при stop_request -> IDLE; RUN при fault || !valid || !power_good || !command_valid -> FAULT; FAULT->OFF только reset_request && valid && power_good && !fault; иначе FAULT держать.",
                "IDLE напрямую в RUN запрещён. OFF сам в IDLE без valid/power_good запрещён. FAULT по таймеру, command или confirm не сбрасывать.",
                "state_machine_update не вызывать рекурсивно из helper-функций. Board/HMI из state_machine.c не вызывать: это чистая логика, индикация в App.",
                "output_enabled можно задать один раз в конце как outputs->output_enabled = (current_state == STATE_RUN); это считается заданием во всех ветках.",
                "outputs->state и outputs->output_enabled задавай ПОСЛЕ switch, иначе выход отстанет от нового состояния на один вызов.",
                "Условие CONFIRM->RUN перепиши дословно: inputs.confirm && inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault && !inputs.stop_request. Если confirm нет, а входы живые и stop нет, CONFIRM удерживается и ждёт confirm; stop возвращает в STATE_IDLE, авария/недостоверный вход уводит в STATE_FAULT.",
                "Нужны state_machine_init, state_machine_update, state_machine_get_state. Начальное состояние STATE_OFF.",
            ]
        elif item["brick"] == "pwm_output":
            lines += [
                "Заголовок App/pwm_output.h задала система: реализуй ровно pwm_output_init/clamp_frequency/clamp_duty/apply/is_enabled.",
                "Частота ограничивается PWM_FREQ_MIN_HZ/PWM_FREQ_MAX_HZ из config.h, скважность 0..100. Недостоверная команда, частота вне ТЗ или скважность >100: выход запретить и вернуть false, молча не ограничивать команду apply.",
                "enabled=false при valid=true: запретить выход и вернуть true. Включённая валидная команда идёт в board_pwm_apply; is_enabled=true только если плата вернула true.",
            ]
        elif item["brick"] == "diagnostics":
            lines += [
                "Заголовок App/diagnostics.h задала система: реализуй ровно init/record/count/last_code/last_time_ms/has_fault/clear.",
                "Журнал static внутри diagnostics.c. Код 0 записывается, но аварией не считается. clear/init обнуляют счётчик, последний код и время.",
            ]
        elif item["brick"] == "storage":
            lines += [
                "Заголовок App/storage.h задала система: реализуй ровно storage_crc16/record_valid/save/load.",
                "CRC-16/CCITT-FALSE: poly=0x1021, init=0xFFFF, без отражения, xorout=0. Для ASCII 123456789 результат 0x29B1.",
                "NULL или length=0 всегда false. load сначала board_storage_read, затем CRC; битая запись не применяется.",
            ]
        elif item["brick"] == "digital_input":
            lines += [
                "Заголовок App/digital_input.h задала система: реализуй ровно digital_input_init/update.",
                "Кандидат нового уровня должен держаться debounce_ms по now_ms с учётом переполнения uint32_t. Недостоверный вход: valid=false, стабильный уровень не менять, кандидата сбросить.",
                "debounce_ms=0 означает немедленное принятие достоверного уровня. changed=true только в обновлении, где стабильный уровень реально изменился.",
            ]
    elif item["kind"] == "app_header":
        lines.append("App API: состояния OFF/INIT/IDLE/RUN/FAULT, входная структура с power_good/confirm/reset/fault/now_ms, публичный getter состояния для тестов.")
    elif item["kind"] == "app_source":
        lines += [
            "Заголовок App/app.h задала система: реализуй ровно app_init/app_update/app_get_state и используй state_machine.h, а не второй автомат.",
            "App: старт OFF, IDLE только при valid/power_good/command_valid, RUN только через CONFIRM и confirm, авария режет выход, FAULT держится до reset_request в OFF.",
            "output_enabled — разрешение логики только в STATE_RUN, а не доказательство, что плата применила выход. Принятые кирпичи вызывай по их системным заголовкам, API не выдумывай.",
        ]
    elif item["kind"] == "tests":
        lines.append("Тесты: main и минимум 8 assert; края, недостоверный вход, авария, reset, запрещённый переход. Внутренний static не трогать.")
    arch_slice = _architecture_slice(architecture, item)
    if arch_slice:
        lines += ["", "--- Из принятой архитектуры только текущий этап ---",
                  arch_slice,
                  "Всю архитектуру в контексте не держи: делай только этот файл."]
    lines.append("Планируемые файлы: " + ", ".join(planned))
    lines.append("Включай только уже принятые заголовки ниже, свой заголовок, Config/config.h и Board/board_api.h; будущие файлы не включай.")
    lines.append("Include запланированным путём: #include \"Config/config.h\", #include \"Board/board_api.h\", #include \"App/<модуль>.h\".")
    for rel in sorted(accepted):
        if not rel.endswith(".h"):
            continue
        own_header = "App/%s.h" % item["brick"] if item["brick"] else None
        if item["kind"] in ("header", "source") and rel not in (
                "Config/config.h", "Board/board_api.h", own_header):
            continue
        shown = accepted[rel] if rel in ("Config/config.h", "Board/board_api.h", own_header)             else _header_signatures(accepted[rel])
        lines += ["", "--- Уже принятый заголовок %s ---" % rel, shown.strip()]
    return "\n".join(lines)


def _architecture_decision_lines(state):
    """Точные решения ТЗ, которые слабая модель обязана перенести в архитектуру."""
    lines = []
    pwm_source = choice_of(state, "pwm_command_source")
    pwm_text = {
        "stored_settings": "команда PWM берётся из сохранённых настроек; человек только start/stop/confirm",
        "human_controls": "команда PWM задаётся органами управления человека: энкодер/кнопки/дисплей",
        "communication": "команда PWM приходит по связи от владельца/внешней системы",
        "control_loop": "команда PWM формируется контуром управления/ТАУ по измерению",
        "fixed_config": "команда PWM задана фиксированной конфигурацией из Config",
    }.get(pwm_source)
    if "pwm_output" in state.get("bricks", {}) and pwm_text:
        lines.append("- pwm_command_source (pwm_output): %s." % pwm_text)
    diagnostics_writer = choice_of(state, "diagnostics_writer")
    diagnostics_text = {
        "app": "diagnostics пишет только App: авария, reset и смена состояния; модуль diagnostics только хранит журнал",
        "app_and_protection": "diagnostics пишут App и защита; модуль diagnostics только хранит журнал",
    }.get(diagnostics_writer)
    if "diagnostics" in state.get("bricks", {}) and diagnostics_text:
        lines.append("- diagnostics_writer (diagnostics): %s." % diagnostics_text)
    if "state_machine" in state.get("bricks", {}):
        lines.append("- Безопасное состояние (state_machine/pwm_output): "
                     "вне RUN выход запрещён, output_enabled=false.")
    return lines


def _architecture_with_system_decisions(text, state):
    """Мягкий режим 7B: основа модели, известные решения ТЗ фиксирует система."""
    marker = "## Решения стыков и безопасное состояние"
    if marker in text:
        return text
    lines = _architecture_decision_lines(state)
    if not lines:
        return text
    return (text.rstrip() + "\n\n" + marker +
            " (зафиксировано системой по ТЗ)\n" + "\n".join(lines) + "\n")


def _architecture_prompt(state, directory, planned, errors=None, previous=None):
    lines = [
        "КРИТИЧНО: сначала разработай структуру проекта целиком, код пока не пиши.",
        "Ответ — только ARCHITECTURE.md на русском, без пересказа ТЗ и без кода функций.",
        "Структура внутри утверждённых кирпичей: новые кирпичи, пины, регистры и API вне системных контрактов не выдумывай.",
        "Обязательные разделы ровно: Дерево файлов; Модули; Интерфейсы и стыки; Поток данных и состояний; Расчёты и ТАУ; Тесты; Границы системы.",
        "Назови каждый кирпич по его id и каждый планируемый файл по полному пути.",
        "Для каждого модуля: ответственность, входы, выходы, безопасное состояние и тест.",
        "Стыки реши явно: pwm_command_source и diagnostics_writer, если эти кирпичи есть; перепиши само решение из ТЗ, а не только название стыка.",
        "В раздел интерфейсов дословно перенеси строки решений ниже, если они есть:",
        *(_architecture_decision_lines(state) or ["- особых решений стыков нет"]),
        "Если есть state_machine, распиши OFF/IDLE/CONFIRM/RUN/FAULT и безопасное состояние: выход запрещён вне RUN.",
        "В расчётах используй главные цифры ТЗ ниже; одинаковые общие фразы всем модулям запрещены.",
        "Config задаёт цифры ТЗ, Board — заглушки платы, App — логика/расчёты/ТАУ, Tests — host-проверка.",
        "",
        project_header_text(state, directory, planned),
        "Цифры ТЗ: " + ", ".join(
            "%s=%s %s" % (k, _fmt_num(v["value"]), v["unit"])
            for k, v in state.get("params", {}).items()),
    ]
    if errors:
        lines += ["", "ПРЕДЫДУЩАЯ АРХИТЕКТУРА ОТКЛОНЕНА. Не копируй её вслепую: "
                      "напиши исправленную архитектуру целиком и закрой ошибки:"]
        lines += ["- " + e for e in _dedupe_errors(errors)]
    return "\n".join(lines)


def _ensure_architecture(state, directory, root, planned, model, ctx, predict,
                         strong_model, file_state, state_path):
    """Модель сначала проектирует структуру; без неё файлы не генерируются."""
    import hashlib, json
    path = "ARCHITECTURE.md"
    full = os.path.join(root, path)
    candidates = []
    existing_paths = [full,
                      os.path.join(root, "rejected", path + ".attempt2"),
                      os.path.join(root, "rejected", path + ".attempt1")]
    for candidate_path in existing_paths:
        if not os.path.exists(candidate_path):
            continue
        text = open(candidate_path, encoding="utf-8").read()
        patched = _architecture_with_system_decisions(text, state)
        errors = _dedupe_errors(modelcheck.architecture_errors(patched, state, planned))
        candidates.append({"code": patched, "errors": errors, "attempt": 0,
                           "model": model, "source": os.path.basename(candidate_path)})
        if not errors:
            with open(full, "w", encoding="utf-8") as f:
                f.write(patched)
            old = file_state.get(path, {})
            file_state[path] = {
                "status": "accepted",
                "attempts": old.get("attempts", 0),
                "selected_attempt": old.get("selected_attempt", 0),
                "selected_source": os.path.basename(candidate_path),
                "errors": [], "defects": [], "score": 0,
                        "behavior_failure_count": 0,
                "sha256": hashlib.sha256(patched.encode()).hexdigest(),
                "model": old.get("model", model)}
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(file_state, f, ensure_ascii=False, indent=2)
            print("Архитектура уже принята: MODEL-FILES/ARCHITECTURE.md")
            return patched, 0
    if candidates:
        best = _select_candidate(candidates)
        print("Существующая архитектура с недостатками, штраф %d; пробуем улучшить" %
              sum(d["weight"] for d in _defects(best["errors"])))
    errors = None
    previous = None
    attempts = (1, 2, 3) if strong_model and strong_model != model else (1, 2)
    for attempt in attempts:
        attempt_model = strong_model if attempt == 3 else model
        print("\n=== Архитектура проекта, попытка %d, модель %s ===" % (attempt, attempt_model))
        prompt = _architecture_prompt(state, directory, planned, errors, previous)
        print("Пакет архитектуры: %d символов" % len(prompt))
        try:
            raw, meta = ollama_generate(prompt, attempt_model, ctx, max(predict, 2048))
        except KeyboardInterrupt:
            print("Остановлено владельцем на архитектуре.")
            return None, 130
        except OSError as exc:
            print("BLOCKED: Ollama недоступна на архитектуре (%s)" % exc)
            return None, 2
        text = _strip_outer_fence(raw).strip() + "\n"
        patched = _architecture_with_system_decisions(text, state)
        errors = _dedupe_errors(modelcheck.architecture_errors(patched, state, planned))
        if meta.get("done_reason") == "length":
            errors.append("архитектура обрезана лимитом токенов")
        candidates.append({"code": patched, "errors": errors, "attempt": attempt,
                           "model": attempt_model, "source": "attempt%d" % attempt})
        if not errors:
            text = patched
            with open(full, "w", encoding="utf-8") as f:
                f.write(text)
            file_state[path] = {"status": "accepted", "attempts": attempt,
                                "selected_attempt": attempt, "selected_source": "attempt%d" % attempt,
                                "errors": [], "defects": [], "score": 0,
                        "behavior_failure_count": 0,
                                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                                "model": attempt_model}
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(file_state, f, ensure_ascii=False, indent=2)
            print("ПРИНЯТА архитектура: MODEL-FILES/ARCHITECTURE.md")
            print(text)
            return text, 0
        rejected = os.path.join(root, "rejected", path + ".attempt%d" % attempt)
        os.makedirs(os.path.dirname(rejected), exist_ok=True)
        with open(rejected, "w", encoding="utf-8") as f:
            f.write(text)
        print("Архитектура с недостатками, штраф %d:" %
              sum(d["weight"] for d in _defects(errors)))
        for err in errors:
            print("-", err)
        previous = text
    best = _select_candidate(candidates)
    text = best["code"]
    defects = _defects(best["errors"])
    with open(full, "w", encoding="utf-8") as f:
        f.write(text)
    file_state[path] = {"status": "accepted" if not best["errors"] else "selected_with_defects",
                        "attempts": attempts[-1],
                        "selected_attempt": best["attempt"],
                        "selected_source": best["source"],
                        "errors": _dedupe_errors(best["errors"]),
                        "defects": defects,
                        "score": sum(d["weight"] for d in defects),
                        "behavior_failure_count": _behavior_failure_count(best),
                        "sha256": hashlib.sha256(text.encode()).hexdigest(),
                        "model": best["model"]}
    with open(state_path, "w", encoding="utf-8") as f:
        json.dump(file_state, f, ensure_ascii=False, indent=2)
    print("ВЫБРАНА лучшая архитектура с недостатками, штраф %d; файлы генерируем дальше" %
          file_state[path]["score"])
    return text, 0


def project_header_text(state, directory, planned):
    """Карта запуска: владелец видит, какой проект и какое дерево в работе."""
    lines = [VERSION, cmd_status_text(state, directory), "Кирпичи проекта:"]
    for bid, rec in state.get("bricks", {}).items():
        brick = BRICKS.get(bid, {})
        approved = rec.get("approved")
        variant = ""
        if approved is not None and brick.get("variants"):
            variant = " — " + brick["variants"][approved]["name"]
        lines.append("- %s (%s)%s" % (bid, brick.get("title", bid), variant))
    lines.append("Дерево файлов MODEL-FILES:")
    for rel in planned:
        lines.append("- " + rel)
    return "\n".join(lines)


class _Tee:
    """Полный вывод в файл и тот же вывод в терминал, сброс после каждой записи."""
    def __init__(self, terminal, log):
        self.terminal = terminal
        self.log = log
        self.encoding = getattr(terminal, "encoding", "utf-8")
    def write(self, text):
        self.log.write(text)
        self.log.flush()
        return self.terminal.write(text)
    def flush(self):
        self.log.flush()
        self.terminal.flush()
    def isatty(self):
        return getattr(self.terminal, "isatty", lambda: False)()


def cmd_run_model_files(directory, model="qwen2.5-coder:7b", predict=None, ctx=None,
                        only=None, force=False, strong_model=None):
    """Запуск по файлам с полным журналом: терминал может обрезать прокрутку."""
    import datetime
    if not os.path.exists(_state_path(directory)):
        return _cmd_run_model_files_impl(directory, model, predict, ctx, only, force, strong_model)
    root = os.path.join(directory, "MODEL-FILES")
    os.makedirs(root, exist_ok=True)
    log_path = os.path.join(root, "RUN-LOG.txt")
    print("Полный вывод запуска пишется в файл: %s" % log_path, flush=True)
    old_stdout, old_stderr = sys.stdout, sys.stderr
    with open(log_path, "a", encoding="utf-8") as log:
        stamp = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        log.write("\n===== ЗАПУСК %s =====\n" % stamp)
        log.write("Проект: %s\nМодель: %s\nСильная модель: %s\n" %
                  (directory, model, strong_model or "нет"))
        log.flush()
        sys.stdout = _Tee(old_stdout, log)
        sys.stderr = _Tee(old_stderr, log)
        try:
            rc = _cmd_run_model_files_impl(directory, model, predict, ctx, only, force, strong_model)
        except BaseException as exc:
            print("ЗАПУСК ПРЕРВАН: %s: %s" % (type(exc).__name__, exc), flush=True)
            raise
        finally:
            sys.stdout, sys.stderr = old_stdout, old_stderr
        log.write("===== КОНЕЦ ЗАПУСКА, код %s =====\n" % rc)
        log.flush()
    print("Полный вывод сохранён: %s" % log_path, flush=True)
    print("Недостатки: %s" % os.path.join(root, "DEFECTS.md"), flush=True)
    return rc


def _cmd_run_model_files_impl(directory, model="qwen2.5-coder:7b", predict=None, ctx=None,
                        only=None, force=False, strong_model=None):
    import hashlib, json
    state = load_state(_state_path(directory))
    ok, reasons = gate(state)
    if not ok:
        print("СТОП: ворота ТЗ закрыты, модель не зовётся")
        for reason in reasons:
            print("-", reason)
        return 2
    ctx = ctx or 4096
    predict = predict or (1024 if ":3b" in model.lower() else 1536)
    root = os.path.join(directory, "MODEL-FILES")
    os.makedirs(root, exist_ok=True)
    system_files = system_model_files(state)
    for rel, text in system_files.items():
        full = os.path.join(root, rel)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)
    state_path = os.path.join(root, "state.json")
    file_state = {}
    if os.path.exists(state_path):
        try:
            file_state = json.load(open(state_path, encoding="utf-8"))
        except (OSError, ValueError):
            file_state = {}
    plan = model_file_plan(state)
    planned = sorted(system_files) + [item["path"] for item in plan]
    print(project_header_text(state, directory, planned))
    architecture = None
    if not only:
        architecture, rc = _ensure_architecture(
            state, directory, root, planned, model, ctx, predict,
            strong_model, file_state, state_path)
        if architecture is None:
            return rc
    accepted = dict(system_files)
    for item in plan:
        full = os.path.join(root, item["path"])
        rec = file_state.get(item["path"], {})
        if rec.get("status") in ("accepted", "selected_with_defects") and os.path.exists(full):
            text = open(full, encoding="utf-8").read()
            if hashlib.sha256(text.encode()).hexdigest() == rec.get("sha256"):
                accepted[item["path"]] = text
    # Ранее принятое перепроверяем текущими правилами: принятый по слабой
    # проверке файл не становится фактом навсегда. Ошибки существующего
    # варианта пересчитываются после новой нормализации, а не берутся из
    # старого state.json.
    revalidated = {}
    for item in plan:
        path = item["path"]
        if path not in accepted:
            continue
        known = dict(system_files)
        known.update({p: accepted[p] for p in accepted if p != path})
        code = modelcheck.normalize_code(path, accepted[path], planned, known)
        errors = _candidate_errors(path, code, known, planned)
        defects = _defects(errors)
        revalidated[path] = {"code": code, "errors": errors}
        if errors:
            print("Ранее выбранный файл имеет недостатки, штраф %d: %s" %
                  (sum(d["weight"] for d in defects), path))
            for err in errors:
                print("-", err)
        if code != accepted[path]:
            print("Механически нормализован существующий файл: %s" % path)
        accepted[path] = code
        old = file_state.get(path, {})
        file_state[path] = dict(
            old,
            status="accepted" if not errors else "selected_with_defects",
            errors=_dedupe_errors(errors), defects=defects,
            score=sum(d["weight"] for d in defects),
            behavior_failure_count=_behavior_failure_count(errors),
            sha256=hashlib.sha256(code.encode()).hexdigest())
        with open(os.path.join(root, path), "w", encoding="utf-8") as f:
            f.write(code)
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(file_state, f, ensure_ascii=False, indent=2)
    for item in plan:
        path = item["path"]
        if only and path != only:
            continue
        if path in accepted and not force and file_state.get(path, {}).get("status") == "accepted":
            print("Уже принят без недостатков, пропускаю: %s" % path)
            continue
        existing = os.path.join(root, path)
        if os.path.exists(existing):
            backup = os.path.join(root, "rejected", path + ".manual.bak")
            os.makedirs(os.path.dirname(backup), exist_ok=True)
            with open(existing, encoding="utf-8") as src, open(backup, "w", encoding="utf-8") as dst:
                dst.write(src.read())
            print("Существующий непринятый файл сохранён: MODEL-FILES/rejected/%s.manual.bak" % path)
        candidates = []
        if path in revalidated:
            rec = file_state.get(path, {})
            candidates.append({"code": revalidated[path]["code"],
                               "errors": revalidated[path]["errors"],
                               "behavior_failure_count": _behavior_failure_count(
                                   revalidated[path]["errors"]),
                               "attempt": rec.get("selected_attempt", 0),
                               "model": rec.get("model", model), "source": "existing"})
        elif os.path.exists(existing):
            code = _strip_code_fence(open(existing, encoding="utf-8").read())
            code = modelcheck.normalize_code(path, code, planned, accepted)
            existing_errors = _candidate_errors(
                path, code, accepted, sorted(accepted) + [path])
            candidates.append({"code": code, "errors": existing_errors,
                               "behavior_failure_count": _behavior_failure_count(existing_errors),
                               "attempt": 0, "model": model, "source": "existing"})
            print("Существующий файл после нормализации: штраф %d" %
                  sum(d["weight"] for d in _defects(existing_errors)))
        if not force:
            salvage_paths = [os.path.join(root, "rejected", path + ".attempt3"),
                             os.path.join(root, "rejected", path + ".attempt2"),
                             os.path.join(root, "rejected", path + ".attempt1")]
            for candidate_path in salvage_paths:
                if not os.path.exists(candidate_path):
                    continue
                code = _strip_code_fence(open(candidate_path, encoding="utf-8").read())
                code = modelcheck.normalize_code(path, code, planned, accepted)
                salvage_errors = _candidate_errors(
                    path, code, accepted, sorted(accepted) + [path])
                attempt_no = int(candidate_path.rsplit("attempt", 1)[1])
                candidates.append({"code": code, "errors": salvage_errors,
                                   "behavior_failure_count": _behavior_failure_count(salvage_errors),
                                   "attempt": attempt_no, "model": model,
                                   "source": os.path.basename(candidate_path)})
                print("Ранее отклонённый вариант %s: штраф %d" %
                      (os.path.basename(candidate_path),
                       sum(d["weight"] for d in _defects(salvage_errors))))
        good_enough = [c for c in candidates
                       if _candidate_good_enough(c["errors"])]
        if good_enough and not force:
            best = _select_candidate(good_enough)
            defects = _defects(best["errors"])
            full = os.path.join(root, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(best["code"])
            accepted[path] = best["code"]
            file_state[path] = {
                "status": "accepted" if not best["errors"] else "selected_with_defects",
                "attempts": best["attempt"],
                "selected_attempt": best["attempt"],
                "selected_source": best["source"],
                "errors": _dedupe_errors(best["errors"]), "defects": defects,
                "score": sum(d["weight"] for d in defects),
                "behavior_failure_count": _behavior_failure_count(best),
                "sha256": hashlib.sha256(best["code"].encode()).hexdigest(),
                "model": best["model"]}
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(file_state, f, ensure_ascii=False, indent=2)
            if best["errors"]:
                print("ВЫБРАН существующий вариант %s со штрафом %d; "
                      "компиляция и поведение проходят, модель не зовётся" %
                      (path, file_state[path]["score"]))
            else:
                print("ПРИНЯТ ранее отклонённый файл после перепроверки: %s" % path)
            continue
        errors = None
        previous = None
        attempts = (1, 2, 3)
        attempts_made = 0
        for attempt in attempts:
            attempts_made = attempt
            attempt_model = strong_model if attempt == 3 and strong_model else model
            print("\n=== Файл %s, попытка %d, модель %s, ctx=%d, predict=%d ==="
                  % (path, attempt, attempt_model, ctx, predict))
            prompt = _file_prompt(state, item, accepted, planned, errors, previous,
                                  architecture)
            print("Пакет файла: %d символов" % len(prompt))
            try:
                raw, meta = ollama_generate(prompt, attempt_model, ctx, predict)
            except KeyboardInterrupt:
                print("Остановлено владельцем. Принятые файлы сохранены, продолжить той же командой.")
                return 130
            except OSError as exc:
                print("BLOCKED: Ollama недоступна (%s). Принятые файлы сохранены." % exc)
                return 2
            code = _strip_code_fence(raw)
            code = modelcheck.normalize_code(path, code, planned, accepted)
            errors = _candidate_errors(
                path, code, accepted, sorted(accepted) + [path])
            if meta.get("done_reason") == "length":
                errors.append("[broken] ответ обрезан лимитом токенов")
            candidates.append({"code": code, "errors": errors,
                               "behavior_failure_count": _behavior_failure_count(errors),
                               "attempt": attempt,
                               "model": attempt_model, "source": "attempt%d" % attempt,
                               "done_reason": meta.get("done_reason")})
            if _candidate_good_enough(errors):
                if errors:
                    print("Файл %s: компиляция и поведение проходят, остались "
                          "только мелочи/неполнота штрафом %d; попытки останавливаю" %
                          (path, sum(d["weight"] for d in _defects(errors))))
                break
            rejected = os.path.join(root, "rejected", path + ".attempt%d" % attempt)
            os.makedirs(os.path.dirname(rejected), exist_ok=True)
            with open(rejected, "w", encoding="utf-8") as f:
                f.write(code)
            print("Файл %s с недостатками, штраф %d:" %
                  (path, sum(d["weight"] for d in _defects(errors))))
            for err in errors:
                print("-", err)
            previous = code
        best = _select_candidate(candidates)
        code = best["code"]
        errors = best["errors"]
        defects = _defects(errors)
        full = os.path.join(root, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(code)
        accepted[path] = code
        file_state[path] = {
            "status": "accepted" if not errors else "selected_with_defects",
            "attempts": attempts_made, "selected_attempt": best["attempt"],
            "selected_source": best["source"],
            "errors": _dedupe_errors(errors),
            "defects": defects, "score": sum(d["weight"] for d in defects),
            "behavior_failure_count": _behavior_failure_count(best),
            "sha256": hashlib.sha256(code.encode()).hexdigest(),
            "model": best["model"], "done_reason": best.get("done_reason")}
        with open(state_path, "w", encoding="utf-8") as f:
            json.dump(file_state, f, ensure_ascii=False, indent=2)
        if errors:
            print("ВЫБРАН лучший вариант %s, штраф %d; недостатки подписаны, идём дальше" %
                  (path, file_state[path]["score"]))
        else:
            print("ПРИНЯТ файл: %s" % path)
    if only:
        _write_defects(root, file_state)
        print("Один файл обработан: %s; недостатки: MODEL-FILES/DEFECTS.md" % only)
        return 0
    return cmd_validate_model_files(directory, report_only=True)


def cmd_validate_model_files(directory, report_only=False):
    root = os.path.join(directory, "MODEL-FILES")
    files = {}
    for base, dirs, names in os.walk(root):
        if "rejected" in dirs:
            dirs.remove("rejected")
        for name in names:
            if name.endswith((".c", ".h")):
                full = os.path.join(base, name)
                rel = os.path.relpath(full, root)
                files[rel] = open(full, encoding="utf-8").read()
    state = load_state(_state_path(directory))
    text = "\n".join(path + "\n" + code for path, code in files.items())
    errs = modelcheck.semantic_errors(text, files, state)
    errs += modelcheck.compile_errors(files)
    unique = _dedupe_errors(errs)
    import json
    file_state = {}
    state_file = os.path.join(root, "state.json")
    if os.path.exists(state_file):
        try:
            file_state = json.load(open(state_file, encoding="utf-8"))
        except (OSError, ValueError):
            file_state = {}
    architecture_path = os.path.join(root, "ARCHITECTURE.md")
    if os.path.exists(architecture_path):
        import hashlib
        architecture = open(architecture_path, encoding="utf-8").read()
        patched = _architecture_with_system_decisions(architecture, state)
        plan = model_file_plan(state)
        planned = sorted(system_model_files(state)) + [item["path"] for item in plan]
        architecture_errors = _dedupe_errors(modelcheck.architecture_errors(patched, state, planned))
        if patched != architecture:
            with open(architecture_path, "w", encoding="utf-8") as f:
                f.write(patched)
        old = file_state.get("ARCHITECTURE.md", {})
        defects = _defects(architecture_errors)
        file_state["ARCHITECTURE.md"] = dict(
            old,
            status="accepted" if not architecture_errors else "selected_with_defects",
            errors=_dedupe_errors(architecture_errors), defects=defects,
            score=sum(d["weight"] for d in defects),
            behavior_failure_count=_behavior_failure_count(architecture_errors),
            sha256=hashlib.sha256(patched.encode()).hexdigest())
        with open(state_file, "w", encoding="utf-8") as f:
            json.dump(file_state, f, ensure_ascii=False, indent=2)
    verdict, total, dangerous, broken = _write_defects(root, file_state, unique)
    print("ВАЛИДАТОР ФАЙЛОВ: проект доведён до конца, недостатки подписаны в MODEL-FILES/DEFECTS.md")
    for err in unique:
        print("-", err)
    print(verdict)
    if report_only:
        return 0
    return 2 if dangerous or broken else 0


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    if cmd == "version":
        print(VERSION)
        print("Кирпичей в каталоге: %d, узлов дерева: %d" % (len(BRICKS), len(NODES)))
        return 0
    if cmd == "bricks":
        if len(argv) > 1:
            if argv[1] not in BRICKS:
                print("Нет кирпича %s. Список: python3 main.py bricks" % argv[1])
                return 1
            print(card_text(argv[1], deep=True))
        else:
            for bid in sorted(BRICKS):
                print("%-24s %s" % (bid, BRICKS[bid]["title"]))
        return 0
    if cmd == "init" and len(argv) >= 3:
        return cmd_init(argv[1], " ".join(argv[2:]))
    if cmd == "tz" and len(argv) >= 2:
        answers = None
        if "--answers" in argv:
            answers = argv[argv.index("--answers") + 1]
        return cmd_tz(argv[1], answers)
    if cmd == "migrate" and len(argv) >= 2:
        return cmd_migrate(argv[1])
    if cmd == "status" and len(argv) >= 2:
        state = load_state(_state_path(argv[1]))
        print(cmd_status_text(state, argv[1]))
        return 0 if gate(state)[0] else 2
    if cmd == "run-model" and len(argv) >= 2:
        model = "qwen2.5-coder:14b"
        predict = None
        ctx = None
        args = argv[2:]
        index = 0
        while index < len(args):
            if args[index] == "--predict" and index + 1 < len(args):
                predict = int(args[index + 1])
                index += 2
            elif args[index] == "--ctx" and index + 1 < len(args):
                ctx = int(args[index + 1])
                index += 2
            else:
                model = args[index]
                index += 1
        return cmd_run_model(argv[1], model, predict=predict, ctx=ctx)
    if cmd == "validate-model" and len(argv) >= 2:
        return cmd_validate_model(argv[1])
    if cmd == "run-model-files" and len(argv) >= 2:
        model = "qwen2.5-coder:7b"
        predict = None
        ctx = None
        only = None
        force = False
        strong_model = None
        args = argv[2:]
        index = 0
        while index < len(args):
            if args[index] == "--predict" and index + 1 < len(args):
                predict = int(args[index + 1]); index += 2
            elif args[index] == "--ctx" and index + 1 < len(args):
                ctx = int(args[index + 1]); index += 2
            elif args[index] == "--only" and index + 1 < len(args):
                only = args[index + 1]; index += 2
            elif args[index] == "--force":
                force = True; index += 1
            elif args[index] == "--strong-model" and index + 1 < len(args):
                strong_model = args[index + 1]; index += 2
            else:
                model = args[index]; index += 1
        return cmd_run_model_files(argv[1], model, predict=predict, ctx=ctx,
                                   only=only, force=force,
                                   strong_model=strong_model)
    if cmd == "validate-model-files" and len(argv) >= 2:
        return cmd_validate_model_files(argv[1])
    if cmd == "render" and len(argv) >= 2:
        state = load_state(_state_path(argv[1]))
        write_project(state, argv[1])
        print(cmd_status_text(state, argv[1]))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
