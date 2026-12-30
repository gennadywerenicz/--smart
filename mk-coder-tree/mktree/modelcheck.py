# -*- coding: utf-8 -*-
"""Проверка ответа локальной модели: извлечение файлов, семантика, компиляция.

Валидатор не верит словам модели. Ответ одним куском разбирается на файлы,
файлы компилируются host-компилятором, тесты запускаются. Скелет с пустыми
ветками, константными предикатами аварии/команды, прямым FAULT->RUN,
дублями config.h, отсутствующими include и тестами-заглушками отклоняется.
"""
import os
import re
import shutil
import subprocess
import tempfile


PATH_RE = r"(?:App|Config|Board|Tests)/[A-Za-z0-9_./-]+\.[ch]"

BRICK_WORDS = {
    "state_machine": ("state", "состояни"),
    "pwm_output": ("pwm", "шим"),
    "protection_interlock": ("protect", "interlock", "защит", "блокиров"),
    "digital_input": ("digital_input", "input_debounce", "debounce", "антидребезг"),
    "power_input": ("power_good", "power_input", "питани"),
    "watchdog_safety": ("watchdog", "сторожев"),
    "diagnostics": ("diagnost", "fault_code", "log_error", "диагност"),
    "hmi": ("hmi", "button", "led", "кноп", "индикац"),
    "storage": ("storage", "settings", "crc", "хранен", "настрой"),
    "encoder": ("encoder", "энкодер"),
    "adc_sensor": ("adc", "sensor", "датчик"),
    "dac_output": ("dac",),
    "uart": ("uart",),
    "can": ("can",),
    "i2c_spi": ("i2c", "spi"),
    "logger": ("logger", "log_record", "журнал"),
    "rtc_sleep": ("rtc", "sleep", "сон"),
    "relay_output": ("relay", "реле"),
    "motor_output": ("motor", "двигател"),
    "heater_output": ("heater", "нагревател"),
    "filter_tau": ("filter", "tau", "фильтр"),
    "pulse_capture": ("capture", "захват"),
    "radio_link": ("radio", "радио"),
    "oscilloscope_capture": ("scope", "oscillo", "осциллогр"),
    "foc_motor": ("foc", "park", "clarke", "svpwm"),
    "smps_power": ("smps", "duty_limit", "импульсн"),
}


ARCHITECTURE_SECTIONS = (
    "Дерево файлов", "Модули", "Интерфейсы и стыки",
    "Поток данных и состояний", "Расчёты и ТАУ", "Тесты", "Границы системы")


def architecture_errors(text, state, planned):
    """Архитектура модели обязана покрыть кирпичи, файлы и стыки ТЗ."""
    errs = []
    clean = (text or "").strip()
    if len(clean) < 1200:
        errs.append("архитектура слишком короткая: нет структуры проекта целиком")
    if len(clean) > 16000:
        errs.append("архитектура слишком длинная для пакета слабой модели")
    for section in ARCHITECTURE_SECTIONS:
        if section.lower() not in clean.lower():
            errs.append("в архитектуре нет раздела: %s" % section)
    for bid in state.get("bricks", {}):
        if bid not in clean:
            errs.append("архитектура не покрывает кирпич %s" % bid)
    covered = set(re.findall(r"\b(?:App|Config|Board|Tests)/[A-Za-z0-9_.-]+\.[ch]\b", clean))
    current_dir = None
    for line in clean.splitlines():
        stripped = line.strip().strip("`")
        stripped = re.sub(r"^[│├└─\s]+", "", stripped)
        if stripped in ("App/", "Config/", "Board/", "Tests/"):
            current_dir = stripped
            continue
        if current_dir and re.fullmatch(r"[A-Za-z0-9_.-]+\.[ch]", stripped):
            covered.add(current_dir + stripped)
    for rel in planned:
        if rel not in covered:
            errs.append("архитектура не покрывает файл %s" % rel)
    choices = {p.get("node"): p.get("choice") for p in state.get("path", [])}
    low = clean.lower()
    if "pwm_output" in state.get("bricks", {}):
        if "pwm_command_source" not in clean:
            errs.append("архитектура не решает стык pwm_command_source")
        joint_words = {
            "stored_settings": ("сохранённ", "сохраненн", "настройк"),
            "human_controls": ("энкодер", "кноп", "дисплей"),
            "communication": ("по связи", "команда по связи"),
            "control_loop": ("контур", "тау"),
            "fixed_config": ("config", "конфигурац"),
        }.get(choices.get("pwm_command_source"), ())
        if joint_words and not any(word in low for word in joint_words):
            errs.append("архитектура не записала решение pwm_command_source из ТЗ")
    if "diagnostics" in state.get("bricks", {}):
        if "diagnostics_writer" not in clean:
            errs.append("архитектура не решает стык diagnostics_writer")
        if choices.get("diagnostics_writer") == "app" and "только app" not in low:
            errs.append("архитектура не записала: diagnostics пишет только App")
        if choices.get("diagnostics_writer") == "app_and_protection" and \
                not ("app" in low and "защит" in low):
            errs.append("архитектура не записала: diagnostics пишут App и защита")
    if "state_machine" in state.get("bricks", {}):
        missing = [s for s in ("OFF", "IDLE", "CONFIRM", "RUN", "FAULT")
                   if s not in clean]
        if missing:
            errs.append("архитектура не расписала состояния: %s" % ", ".join(missing))
        if not any(word in low for word in (
                "выход запрещ", "запрещает выход", "output_enabled=false",
                "output_enabled = false", "выход выключ", "низкий уровень",
                "скважность = 0", "скважность=0", "duty = 0", "duty=0",
                "частота = 0", "частота=0", "pwm отключ", "шим отключ")):
            errs.append("архитектура не задала безопасное состояние: выход запрещён")
    params = state.get("params", {})
    if params:
        shown = 0
        for rec in params.values():
            value = rec.get("value")
            forms = {str(value), ("%g" % value) if isinstance(value, (int, float)) else str(value)}
            if any(form in clean for form in forms):
                shown += 1
        if shown < min(4, len(params)):
            errs.append("архитектура не использует главные цифры ТЗ в расчётах")
    if "нормальное состояние работы" in low:
        errs.append("безопасное состояние нельзя писать как нормальную работу")
    if re.search(r"\bP[A-Z]\d+\b|GPIO[A-Z]?->|->(MODER|ODR|IDR|BSRR)\b", clean):
        errs.append("архитектура выдумывает пины/регистры конкретного МК")
    if re.search(r"placeholder|todo|добавьте", clean, re.I):
        errs.append("архитектура содержит заглушки вместо решений")
    return errs


def extract_files(text):
    """Достать файлы из ответа вида ### App/x.c + блок кода.

    Также понимается первая строка блока // App/x.c. Возвращает
    (files, duplicates): files — путь -> код, duplicates — повторные пути
    и конфликтующие одноимённые заголовки в разных папках.
    """
    files = {}
    duplicates = []

    def normalize(code):
        # Папковый и короткий include эквивалентны при -I App/Config/Board;
        # форму модели не переписываем без нужды.
        return code
    pattern = re.compile(
        r"(?:^|\n)#{1,4}\s*`?(" + PATH_RE + r")`?\s*\n+```(?:c|C)?\s*\n(.*?)```",
        re.S)
    for path, code in pattern.findall(text):
        if path in files:
            duplicates.append(path)
        files[path] = normalize(code).strip() + "\n"
    if not files:
        pattern2 = re.compile(r"```(?:c|C)?\s*\n//\s*(" + PATH_RE + r")\s*\n(.*?)```", re.S)
        for path, code in pattern2.findall(text):
            if path in files:
                duplicates.append(path)
            files[path] = normalize(code).strip() + "\n"
    # Дерево файлов тоже обещание: App/config.h в дереве при Config/config.h
    # в коде — дубль имени и неоднозначный #include "config.h".
    tree_paths = set(re.findall(r"\b(" + PATH_RE + r")\b", text))
    section = None
    for line in text.splitlines():
        stripped = line.strip().strip("`")
        if stripped in ("App/", "Config/", "Board/", "Tests/"):
            section = stripped
            continue
        match = re.search(r"[├└]──\s*([A-Za-z0-9_.-]+\.[ch])\b", line)
        if section and match:
            tree_paths.add(section + match.group(1))
    by_base = {}
    for path in sorted(tree_paths | set(files)):
        by_base.setdefault(os.path.basename(path), set()).add(path)
    for base, paths in sorted(by_base.items()):
        if len(paths) > 1 and base.endswith(".h"):
            duplicates.append("%s в нескольких папках: %s" % (base, ", ".join(sorted(paths))))
    return files, duplicates


def _strip_comments(code):
    code = re.sub(r"/\*.*?\*/", " ", code, flags=re.S)
    code = re.sub(r"//[^\n]*", " ", code)
    return code


def _function_bodies(code):
    """Грубый разбор определений функций верхнего уровня: имя -> тело."""
    clean = _strip_comments(code)
    result = {}
    for match in re.finditer(
            r"(?m)^\s*(?:static\s+|inline\s+)*[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*"
            r"\([^;{}]*\)\s*\{", clean):
        name = match.group(1)
        if name in ("if", "while", "for", "switch"):
            continue
        start = match.end() - 1
        depth = 0
        for pos in range(start, len(clean)):
            if clean[pos] == "{":
                depth += 1
            elif clean[pos] == "}":
                depth -= 1
                if depth == 0:
                    result[name] = clean[start + 1:pos]
                    break
    return result



def comment_metrics(code):
    """Русские строки комментариев и строки кода без пустых/препроцессора."""
    comment_lines = 0
    in_block = False
    code_lines = 0
    for line in code.splitlines():
        stripped = line.strip()
        if in_block:
            if re.search(r"[А-Яа-яЁё]", line):
                comment_lines += 1
            if "*/" in line:
                in_block = False
                tail = line.split("*/", 1)[1].strip()
                if tail and not tail.startswith("#"):
                    code_lines += 1
            continue
        if stripped.startswith("/*"):
            if re.search(r"[А-Яа-яЁё]", line):
                comment_lines += 1
            if "*/" not in stripped[2:]:
                in_block = True
            continue
        if stripped.startswith("//"):
            if re.search(r"[А-Яа-яЁё]", line):
                comment_lines += 1
            continue
        if not stripped or stripped.startswith("#"):
            continue
        # Код с русским комментарием в той же строке считается и кодом, и комментарием.
        if re.search(r"//[^\n]*[А-Яа-яЁё]", line) or re.search(r"/\*.*[А-Яа-яЁё].*\*/", line):
            comment_lines += 1
        code_lines += 1
    return comment_lines, code_lines


def uncommented_functions(code):
    """Функции/объявления без русского комментария непосредственно перед ними."""
    lines = code.splitlines()
    missing = []
    pattern = re.compile(
        r"^\s*(?:static\s+|inline\s+)?[A-Za-z_][\w\s\*]*?\b([A-Za-z_]\w*)\s*"
        r"\([^;{}]*\)\s*(\{|;)")
    for idx, line in enumerate(lines):
        match = pattern.match(line)
        if not match or match.group(1) in ("if", "while", "for", "switch", "return"):
            continue
        # Вызов внутри функции не объявление: у него обычно нет типа перед именем
        # из двух слов; pattern выше это в основном отсекает.
        window = "\n".join(lines[max(0, idx - 4):idx + 1])
        if not re.search(r"(//|/\*|\*)[^\n]*[А-Яа-яЁё]", window):
            missing.append(match.group(1))
    return missing


def comment_errors(path, code):
    errs = []
    comments, code_lines = comment_metrics(code)
    required = max(4, (code_lines + 3) // 4)
    if comments < required:
        errs.append("комментариев мало в %s: русских строк %d, нужно минимум %d "
                    "(примерно одна на 4 строки кода)" % (path, comments, required))
    missing = uncommented_functions(code)
    if missing:
        errs.append("нет русского комментария перед функциями/объявлениями %s: %s"
                    % (path, ", ".join(sorted(set(missing))[:8])))
    lines = code.splitlines()
    cast_without_comment = []
    for idx, line in enumerate(lines):
        if re.search(r"\(\s*(?:u?int(?:8|16|32|64)_t|void|float|double|size_t)\s*\)\s*[A-Za-z_(\d]", line):
            window = "\n".join(lines[max(0, idx - 2):idx + 1])
            if not re.search(r"(//|/\*|\*)[^\n]*[А-Яа-яЁё]", window):
                cast_without_comment.append(str(idx + 1))
    if cast_without_comment:
        errs.append("приведения типов без русского объяснения рядом, строки %s: %s"
                    % (path, ", ".join(cast_without_comment[:8])))
    return errs

def semantic_errors(text, files, state=None):
    errs = []
    joined = "\n".join(path + "\n" + code for path, code in files.items()) if files else text
    lower = joined.lower()

    if files:
        for section in ("App/", "Config/", "Board/", "Tests/"):
            if not any(p.startswith(section) for p in files):
                errs.append("нет извлечённых файлов раздела %s" % section)
        if not any(p.startswith("Board/") and p.endswith(".c") for p in files):
            errs.append("нет Board/board_stub.c: объявления платы без безопасных заглушек")
        if not any(p.startswith("Tests/") and p.endswith(".c") for p in files):
            errs.append("нет Tests/test_*.c кодом")

    # Комментарии: русские есть мало — нужны назначение/входы/выходы/
    # безопасное/почему, а не повтор «Логика ...» перед каждой функцией.
    # Комментарии желательны, но не ворота: владелец решил «пусть комментирует
    # как получится, но работает». Блокируют логика, компиляция и тесты.
    if re.search(r"Добавьте|добавьте|Additional|Add tests|Пример:\s*сохранение", joined):
        errs.append("тесты/логика оставлены владельцу: «Добавьте...» вместо готового кода")

    # Пустые ветки и функции, замаскированные комментариями.
    clean = _strip_comments(joined)
    if re.search(r"\b(if|else|case\s+\w+)\b[^{};]*\{\s*\}", clean):
        errs.append("пустые ветки if/else/case: индикация/логика только комментарием")
    bodies = {}
    for path, code in files.items():
        if path.endswith(".c"):
            for name, body in _function_bodies(code).items():
                bodies[name] = body
    empty = [n for n, b in bodies.items() if not b.strip()]
    if empty:
        errs.append("пустые тела функций: %s" % ", ".join(sorted(empty)[:8]))
    constant_predicates = []
    for name, body in bodies.items():
        if re.search(r"(command|fault|power|ready|valid|confirm)", name, re.I) and \
                re.fullmatch(r"\s*return\s+[01]\s*;\s*", body):
            constant_predicates.append(name)
    if constant_predicates:
        errs.append("команда/авария/питание константой, а не входом: %s"
                    % ", ".join(sorted(constant_predicates)))
    fault_case = _case_bodies(clean).get("STATE_FAULT", "")
    if _transition_to(fault_case, "STATE_RUN") or re.search(
            r"case\s+FAULT\s*:.*?=\s*RUN\s*;", clean, re.S):
        errs.append("FAULT напрямую в RUN: нужен явный сброс в OFF и новое подтверждение")
    if re.search(r"\b(stop|disable)_watchdog\s*\(", clean):
        errs.append("остановка watchdog в логике: watchdog кормят из живого цикла, а не выключают")
    if re.search(r"\bset_power_good\s*\(", clean) and "board_power_good" not in clean:
        errs.append("питание сделано setter-ом set_power_good вместо чтения power_good/valid от платы")

    # PWM одним duty без частоты, пределов и запрета — не кирпич PWM.
    bricks = []
    if state:
        bricks = [bid for bid, rec in state.get("bricks", {}).items()
                  if rec.get("approved") is not None]
    if "pwm_output" in bricks or "pwm" in lower:
        app_code = "\n".join(c for p, c in files.items() if p.startswith("App/")).lower()
        if not re.search(r"freq", app_code):
            errs.append("PWM без частоты: только скважность, расчёта периода нет")
        if not re.search(r"(clamp|limit|>=|<=|PWM_FREQ_(MIN|MAX))", joined):
            errs.append("PWM без проверки пределов частоты/скважности из Config")

    # Покрытие утверждённых кирпичей: потерянный storage/digital_input
    # нельзя прятать за общим словом «проект».
    for bid in bricks:
        words = BRICK_WORDS.get(bid, (bid,))
        if not any(w.lower() in lower for w in words):
            errs.append("утверждённый кирпич %s потерян в коде" % bid)

    # Цифры Config обязаны совпасть с ТЗ, а не быть похожими.
    if state and files:
        defines = {}
        for path, code in files.items():
            if path.startswith("Config/"):
                for name, value in re.findall(
                        r"#define\s+([A-Z][A-Z0-9_]*)\s+\(?(-?\d+(?:\.\d+)?)\)?", code):
                    defines[name] = float(value)
        for key, rec in state.get("params", {}).items():
            names = (key.upper(), "CFG_" + key.upper())
            if not any(n in defines for n in names):
                errs.append("в Config нет цифры ТЗ %s" % key)
            elif not any(abs(defines[n] - float(rec["value"])) < 1e-9
                         for n in names if n in defines):
                errs.append("Config %s не совпадает с ТЗ" % key)

    if "CALC " not in text and "CALC " not in joined:
        errs.append("нет расчётов CALC по краям диапазонов")

    tests = "\n".join(c for p, c in files.items() if p.startswith("Tests/"))
    if tests:
        asserts = len(re.findall(r"\bassert\s*\(", tests))
        if asserts < 5:
            errs.append("host-тестов мало: assert=%d, нужны края/авария/reset/недостоверный вход" % asserts)
        if re.search(r"current_state|static\s+.*state", tests) and "app_state" not in tests:
            errs.append("тест лезет во внутреннее static-состояние вместо публичного API")
    return errs


def compile_errors(files):
    """Скомпилировать извлечённый проект и запустить host-тесты."""
    if not files:
        return ["код не извлечён по файлам: компилировать нечего"]
    compiler = shutil.which("gcc") or shutil.which("clang") or shutil.which("cc")
    if not compiler:
        return ["нет gcc/clang/cc: скелет без компиляции не принимается"]
    errs = []
    with tempfile.TemporaryDirectory(prefix="mktree-model-") as tmp:
        for path, code in files.items():
            full = os.path.join(tmp, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as f:
                f.write(code)
        includes = []
        for section in ("App", "Config", "Board", "Tests", "."):
            includes += ["-I", os.path.join(tmp, section)]
        flags = [compiler, "-std=c11", "-Wall", "-Wextra",
                 "-Werror=implicit-function-declaration",
                 "-Werror=return-type"] + includes
        app_sources = [os.path.join(tmp, p) for p in sorted(files)
                       if p.endswith(".c") and not p.startswith("Tests/")
                       and os.path.basename(p) != "main.c"]
        test_sources = [os.path.join(tmp, p) for p in sorted(files)
                        if p.startswith("Tests/") and p.endswith(".c")]
        main_sources = [os.path.join(tmp, p) for p in sorted(files)
                        if os.path.basename(p) == "main.c" and not p.startswith("Tests/")]
        if not test_sources:
            return ["нет Tests/test_*.c для компиляции"]
        test_bin = os.path.join(tmp, "host_tests")
        proc = subprocess.run(flags + app_sources + test_sources + ["-o", test_bin],
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              text=True, timeout=60)
        if proc.returncode != 0:
            tail = "\n".join(proc.stdout.strip().splitlines()[-12:])
            errs.append("[host-compile] компиляция host-тестов упала:\n" + tail)
            return errs
        proc = subprocess.run([test_bin], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True, timeout=10)
        if proc.returncode != 0:
            tail = "\n".join(proc.stdout.strip().splitlines()[-12:])
            errs.append("[host-test] host-тесты упали:\n" + tail)
        if main_sources:
            main_bin = os.path.join(tmp, "app_main")
            proc = subprocess.run(flags + app_sources + main_sources + ["-o", main_bin],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  text=True, timeout=60)
            if proc.returncode != 0:
                tail = "\n".join(proc.stdout.strip().splitlines()[-12:])
                errs.append("[host-compile] компиляция main упала:\n" + tail)
    return errs



def extract_first_code_block(text):
    """Первый fenced block где угодно; проза до и после него не код."""
    match = re.search(r"```[^\n`]*\n(.*?)```", text or "", re.S)
    if match:
        return match.group(1).strip() + "\n"
    return None


def _brace_delta(line, in_block_comment):
    """Изменение глубины {} вне комментариев, строк и символьных литералов."""
    delta = 0
    i = 0
    quote = None
    while i < len(line):
        if in_block_comment:
            end = line.find("*/", i)
            if end < 0:
                return delta, True
            in_block_comment = False
            i = end + 2
            continue
        if quote:
            if line[i] == "\\":
                i += 2
                continue
            if line[i] == quote:
                quote = None
            i += 1
            continue
        if line.startswith("//", i):
            break
        if line.startswith("/*", i):
            in_block_comment = True
            i += 2
            continue
        if line[i] in ("'", '"'):
            quote = line[i]
        elif line[i] == "{":
            delta += 1
        elif line[i] == "}":
            delta -= 1
        i += 1
    return delta, in_block_comment


def _looks_like_trailing_prose(line):
    stripped = line.strip()
    if not stripped:
        return False
    if stripped.startswith("```"):
        return True
    if re.match(r"#{1,6}\s+\S", stripped):
        return True
    if re.match(r"(?:[-*+]|\d+[.)])\s+\S", stripped):
        return True
    # Русская пояснительная проза модели после завершённого кода. Легитимная
    # строка C с русским текстом начинается кодом/кавычкой/комментарием,
    # а не русским словом в начале строки.
    if re.match(r"[А-Яа-яЁё]", stripped):
        return True
    if re.match(r"(?:Explanation|Notes?|Пояснения|Комментарии)\s*:", stripped, re.I):
        return True
    return False


def _truncate_trailing_prose(code):
    """Обрезать markdown/русскую прозу после завершённого верхнего уровня C."""
    lines = (code or "").splitlines()
    depth = 0
    in_block_comment = False
    completed = False
    for idx, line in enumerate(lines):
        stripped = line.strip()
        if depth == 0 and completed and not in_block_comment and \
                _looks_like_trailing_prose(line):
            return "\n".join(lines[:idx]).rstrip() + "\n"
        delta, in_block_comment = _brace_delta(line, in_block_comment)
        depth = max(0, depth + delta)
        if depth == 0 and stripped and not in_block_comment and \
                (stripped.endswith((";", "}")) or stripped == "#endif"):
            # Объявление/определение верхнего уровня завершено. Следующая
            # проза не может быть продолжением этого объявления.
            if not stripped.startswith(("typedef", "struct", "enum")) or \
                    stripped.endswith(";"):
                completed = True
    return code


_CONFIG_MACROS = {
    "ACCEPT_FAULT_MS", "ADC_CHANNELS", "CAN_BAUD", "CAN_IDS", "CONFIRM_MS",
    "CONTROL_PERIOD_MS", "DAC_MAX_V", "DAC_MIN_V", "DAC_STEP_V",
    "DEBOUNCE_MS", "DIGITAL_CHANNELS", "DIGITAL_MAX_HZ", "ENCODER_MAX_HZ",
    "ENV_TEMP_MAX_C", "ENV_TEMP_MIN_C", "FAULT_TIME_MS", "HYSTERESIS",
    "JOURNAL_EVENTS", "LINK_TIMEOUT_MS", "LOG_DAYS", "LOG_EVENTS",
    "LOG_PERIOD_MS", "LOG_RECORDS", "LOGIC_CURRENT_MA", "MAX_ON_S",
    "MEAS_ACCURACY", "MEAS_MAX", "MEAS_MIN", "MIN_ON_S",
    "MOTOR_POLE_PAIRS", "MOTOR_SPEED_MAX_RPM", "OUTPUT_CURRENT_A",
    "OUTPUT_CURRENT_MA", "OVERTEMP_C", "PROTECT_LIMIT_A",
    "PROTECT_LIMIT_C", "PROTECT_LIMIT_KPA", "PULSE_MAX_HZ", "PULSE_MIN_HZ",
    "PULSE_TIMEOUT_MS", "PWM_CHANNELS", "PWM_FREQ_HZ", "PWM_FREQ_MAX_HZ",
    "PWM_FREQ_MIN_HZ", "PWM_STEP_PERCENT", "RADIO_TIMEOUT_MS", "RAMP_S",
    "SCOPE_BANDWIDTH_HZ", "SCOPE_INPUT_MAX_V", "SCOPE_RECORD_MS",
    "SCOPE_SAMPLE_RATE_HZ", "SETTINGS_BYTES", "SLEEP_CURRENT_UA",
    "SMPS_OUTPUT_CURRENT_A", "SMPS_OUTPUT_V", "SMPS_RIPPLE_MV",
    "SNAPSHOT_POST_S", "SNAPSHOT_PRE_S", "SUPPLY_MAX_V", "SUPPLY_MIN_V",
    "UART_BAUD",
}

_CONTRACT_SYMBOL_PATTERNS = {
    "App/state_machine.h": r"(?:state_machine_\w+|STATE_(?:OFF|IDLE|CONFIRM|RUN|FAULT))",
    "App/pwm_output.h": r"pwm_output_\w+",
    "App/diagnostics.h": r"(?:diagnostics_\w+|DIAGNOSTICS_\w+)",
    "App/storage.h": r"storage_\w+",
    "App/digital_input.h": r"digital_input_\w+",
    "App/app.h": r"(?:app_(?:init|update|get_state|inputs_t|outputs_t)|APP_DIAGNOSTIC_\w+)",
    "Board/board_api.h": r"(?:board_\w+|BOARD_\w+)",
}


def _include_basenames(code):
    return [os.path.basename(inc)
            for inc in re.findall(r'#include\s+"([^"]+)"', code)]


def _dedupe_equivalent_includes(code):
    """Один заголовок один раз, даже если модель дала config.h и Config/config.h."""
    seen = set()
    lines = []
    for line in code.splitlines():
        match = re.match(r'\s*#include\s+"([^"]+)"', line)
        if match:
            base = os.path.basename(match.group(1))
            if base in seen:
                continue
            seen.add(base)
        lines.append(line)
    return "\n".join(lines) + ("\n" if code.endswith("\n") else "")


def _declared_symbols(header_code):
    """Имена из системного заголовка: define, типы и объявления функций."""
    clean = _strip_comments(header_code or "")
    symbols = set(re.findall(r"#define\s+([A-Za-z_]\w*)", clean))
    symbols.update(re.findall(r"\b([A-Za-z_]\w*_t)\b", clean))
    symbols.update(re.findall(r"\b(STATE_[A-Z]+)\b", clean))
    for name in re.findall(
            r"(?m)^\s*(?:[A-Za-z_][\w\s\*]*?)\b([A-Za-z_]\w*)\s*\([^;{}]*\)\s*;",
            clean):
        if name not in ("if", "while", "for", "switch"):
            symbols.add(name)
    return symbols


def normalize_code(path, code, planned_paths=(), known_files=None):
    """Механические исправления, ради которых модель гонять не надо.

    Проза вокруг кода, дубли typedef/include и отсутствующие системные
    include по реально используемым символам чинит система. Логику модель
    всё равно пишет сама. Include добавляется только для запланированного
    заголовка и только если эквивалентной формы ещё нет.
    """
    fenced = extract_first_code_block(code)
    if fenced is not None:
        code = fenced
    elif path.endswith((".c", ".h")):
        code = _truncate_trailing_prose(code)
    if path.endswith(".c"):
        # Модель часто копирует typedef из системного заголовка в исходник.
        # Типы контракта уже объявлены заголовком: дубли убирает система.
        contract_types = (
            "state_machine_state_t|state_machine_inputs_t|"
            "state_machine_outputs_t|pwm_output_command_t|"
            "digital_input_result_t|app_inputs_t|app_outputs_t")
        code = re.sub(
            r"typedef\s+(?:enum|struct)\s*\{.*?\}\s*(?:%s)\s*;\s*" % contract_types,
            "", code, flags=re.S)
    pure_logic = os.path.basename(path) in (
        "state_machine.c", "diagnostics.c", "digital_input.c")
    if pure_logic:
        # Чистая логика: чужие заголовки механически убираем, вызовы чужих
        # модулей всё равно поймает компиляция/валидатор. Board сюда не
        # добавляем даже при board_* в коде: это ошибка логики, не стыка.
        own = os.path.splitext(os.path.basename(path))[0] + ".h"
        code = re.sub(
            r'(?m)^\s*#include\s+"(?!(?:[^"]*/)?%s")[^"]+"\s*\n' % re.escape(own),
            "", code)
    code = _dedupe_equivalent_includes(code)

    planned = [p for p in (planned_paths or ()) if p.endswith(".h")]
    if known_files:
        planned += [p for p in known_files if p.endswith(".h") and p not in planned]
    planned_by_base = {os.path.basename(p): p for p in planned}
    included = set(_include_basenames(code))
    # Символы ищем вне комментариев и строк: упоминание в пояснении не стык.
    searchable = re.sub(r'"(?:\\.|[^"\\])*"', '""', _strip_comments(code))
    searchable = re.sub(r"'(?:\\.|[^'\\])'", "' '", searchable)
    locally_defined = set(re.findall(r"#define\s+([A-Za-z_]\w*)", searchable))
    prefix = []

    def add_include(header_path):
        if header_path in planned and os.path.basename(header_path) not in included:
            prefix.append('#include "%s"' % header_path)
            included.add(os.path.basename(header_path))

    if re.search(r"\b(u?int(8|16|32|64)_t|size_t)\b", searchable) and \
            "#include <stdint.h>" not in code and "#include <stddef.h>" not in code:
        prefix.append("#include <stdint.h>")
    if re.search(r"\bbool\b", searchable) and "#include <stdbool.h>" not in code:
        prefix.append("#include <stdbool.h>")

    if not pure_logic:
        # Config: точные макросы принятого config.h, если он известен;
        # иначе только известные цифры ТЗ, а не любое слово капсом.
        if "Config/config.h" in planned:
            config_symbols = set()
            if known_files and "Config/config.h" in known_files:
                config_symbols = _declared_symbols(known_files["Config/config.h"])
            config_symbols |= _CONFIG_MACROS
            used = [name for name in config_symbols
                    if name not in locally_defined and
                    re.search(r"\b%s\b" % re.escape(name), searchable)]
            if used:
                add_include("Config/config.h")
        # Контрактные и прочие запланированные заголовки по символам.
        for header_path in planned:
            if header_path == "Config/config.h" or header_path == path:
                continue
            if os.path.basename(header_path) in included:
                continue
            symbols = set()
            if known_files and header_path in known_files:
                symbols = _declared_symbols(known_files[header_path])
            pattern = _CONTRACT_SYMBOL_PATTERNS.get(header_path)
            if not pattern:
                stem = os.path.splitext(os.path.basename(header_path))[0]
                if stem not in ("app", "config", "board_api"):
                    pattern = r"%s_\w+" % re.escape(stem)
            used_pattern = bool(pattern and re.search(
                r"\b(?:%s)\b" % pattern, searchable))
            used_symbol = any(
                name not in locally_defined and
                re.search(r"\b%s\b" % re.escape(name), searchable)
                for name in symbols)
            if used_pattern or used_symbol:
                add_include(header_path)

    if path.endswith(".c") and not path.startswith("Tests/"):
        own = os.path.splitext(os.path.basename(path))[0] + ".h"
        if own in planned_by_base:
            add_include(planned_by_base[own])
    if prefix:
        lines = code.splitlines()
        insert_at = 0
        if path.endswith(".h"):
            for idx, line in enumerate(lines[:8]):
                if line.strip().startswith("#define") and "_H" in line:
                    insert_at = idx + 1
                    break
        # Вставляем после существующих include, сохраняя комментарии и
        # порядок модели; ведущий комментарий файла остаётся первым.
        last_include = None
        for idx, line in enumerate(lines):
            if re.match(r"\s*#include\s+[<\"]", line):
                last_include = idx
            elif last_include is not None and line.strip():
                break
        if last_include is not None:
            insert_at = max(insert_at, last_include + 1)
        elif insert_at == 0:
            # Ведущий комментарий файла остаётся первым.
            in_block = False
            for idx, line in enumerate(lines):
                stripped = line.strip()
                if in_block:
                    insert_at = idx + 1
                    if "*/" in stripped:
                        in_block = False
                    continue
                if not stripped or stripped.startswith("//"):
                    insert_at = idx + 1
                    continue
                if stripped.startswith("/*"):
                    insert_at = idx + 1
                    in_block = "*/" not in stripped[2:]
                    continue
                break
        lines[insert_at:insert_at] = prefix
        code = "\n".join(lines) + "\n"
    return code

def _case_bodies(clean):
    """Тела case STATE_* до следующего case/default, без захвата чужих веток."""
    marks = list(re.finditer(r"case\s+(STATE_\w+)\s*:|default\s*:", clean))
    result = {}
    for idx, mark in enumerate(marks):
        if not mark.group(1):
            continue
        end = marks[idx + 1].start() if idx + 1 < len(marks) else len(clean)
        result[mark.group(1)] = clean[mark.end():end]
    return result


def _transition_to(body, state):
    return bool(re.search(
        r"(?:=\s*%s\s*;|set_state\s*\(\s*%s\b|transition_to\s*\(\s*%s\b)"
        % (state, state, state), body))


def file_errors(path, code, planned_paths):
    """Проверка одного файла при генерации по файлам."""
    errs = []
    text = code.strip()
    if text.startswith("```"):
        errs.append("ответ должен быть только кодом файла, без markdown-блока")
    if re.search(r"Placeholder|TODO|Additional tests|Добавьте|добавьте", code, re.I):
        errs.append("заглушки/«Добавьте» запрещены")
    # Плотность и форма комментариев файл не блокируют.
    planned_bases = {os.path.basename(p) for p in planned_paths}
    planned_set = set(planned_paths)
    for inc in re.findall(r'#include\s+"([^"]+)"', code):
        # Короткая форма и запланированный путь эквивалентны: компилятор
        # получает -I корня и папок App/Config/Board/Tests.
        if inc not in planned_set and os.path.basename(inc) not in planned_bases:
            errs.append("include несуществующего файла %s" % inc)
        elif "/" in inc and inc not in planned_set:
            errs.append("include с незапланированным путём: %s" % inc)
    if path.endswith(".h") and "#ifndef" not in code:
        errs.append("заголовок без include guard")
    if path.endswith(".h") and _function_bodies(code):
        errs.append("в заголовке тела функций: только типы и объявления")
    if not path.startswith("Tests/") and re.search(r"\bint\s+main\s*\(", code):
        errs.append("main вне Tests: будет дубль при host-тестах")
    if path.endswith(".c"):
        own = os.path.splitext(os.path.basename(path))[0] + ".h"
        if own in planned_bases and own not in code and os.path.basename(path) != "board_stub.c":
            errs.append("исходник не включает свой заголовок %s" % own)
        bodies = _function_bodies(code)
        empty = [n for n, b in bodies.items() if not b.strip()]
        if empty:
            errs.append("пустые тела функций: %s" % ", ".join(sorted(empty)))
        for name, body in bodies.items():
            if re.search(r"(command|fault|power|ready|valid|confirm)", name, re.I) and \
                    re.fullmatch(r"\s*return\s+[01]\s*;\s*", body):
                errs.append("предикат %s константой вместо входа" % name)
    clean = _strip_comments(code)
    if re.search(r"\b(if|else)\b[^{};]*\{\s*\}", clean):
        errs.append("пустые ветки if/else")
    if re.search(r"\b(stop|disable)_watchdog\s*\(", clean):
        errs.append("остановка watchdog запрещена")
    base = os.path.basename(path)
    lower = clean.lower()
    if base == "state_machine.c":
        switches = re.findall(r"switch\s*\(\s*([^)]+)\)", clean)
        if not switches or not any("state" in x.lower() for x in switches):
            errs.append("state_machine переключается не по текущему состоянию, а по команде/входу")
        if any("command" in x.lower() and "state" not in x.lower() for x in switches):
            errs.append("switch по command запрещён: команда вход, состояние хранится отдельно")
        # Контракт задаёт система: выдуманные коды команд и старый API не
        # чинятся ремонтом, файл переписывается под state_machine.h.
        for token in ("state_machine_inputs_t", "state_machine_outputs_t",
                      "state_machine_init", "state_machine_get_state",
                      "valid", "power_good", "command_valid", "start_request",
                      "stop_request", "confirm", "reset_request", "fault"):
            if token not in clean:
                errs.append("state_machine не использует обязательный контракт/вход %s" % token)
        if re.search(r"\.command\b|->command\b|command\s*==\s*0x", clean):
            errs.append("выдуманные коды command запрещены: используй start/stop/confirm/reset из state_machine.h")
        bodies = _function_bodies(clean)
        update_body = bodies.get("state_machine_update", "")
        for name, body in bodies.items():
            if name != "state_machine_update" and "state_machine_update(" in body:
                errs.append("рекурсия: %s вызывает state_machine_update; helper только меняет состояние" % name)
        if re.search(r"\bboard_\w+\s*\(", clean):
            errs.append("state_machine вызывает Board/HMI: чистая логика без платы, индикация в App")
        cases = _case_bodies(clean)
        for state in ("STATE_OFF", "STATE_IDLE", "STATE_CONFIRM", "STATE_RUN", "STATE_FAULT"):
            if state not in cases:
                errs.append("нет ветки %s в switch по текущему состоянию" % state)
        off = cases.get("STATE_OFF", "")
        if _transition_to(off, "STATE_IDLE") and not all(
                x in off for x in ("valid", "power_good", "command_valid", "fault")):
            errs.append("OFF сам уходит в IDLE без valid/power_good/command_valid/!fault")
        idle = cases.get("STATE_IDLE", "")
        if _transition_to(idle, "STATE_RUN"):
            errs.append("IDLE напрямую в RUN запрещён: сначала STATE_CONFIRM и отдельное confirm")
        if not _transition_to(idle, "STATE_CONFIRM"):
            errs.append("IDLE не переходит в STATE_CONFIRM по start_request")
        elif not all(x in idle for x in (
                "start_request", "valid", "power_good", "command_valid", "fault")) and not (
                "ready" in idle and all(x in update_body for x in (
                    "valid", "power_good", "command_valid", "fault"))):
            errs.append("IDLE->CONFIRM без start_request/valid/power_good/command_valid/!fault")
        confirm_case = cases.get("STATE_CONFIRM", "")
        if _transition_to(confirm_case, "STATE_RUN") and not all(
                x in confirm_case for x in ("confirm", "valid", "power_good", "command_valid", "fault", "stop_request")):
            errs.append("CONFIRM->RUN без confirm/valid/power_good/command_valid/!fault/!stop_request")
        if not _transition_to(confirm_case, "STATE_IDLE"):
            errs.append("CONFIRM не возвращается в IDLE при stop_request")
        run = cases.get("STATE_RUN", "")
        if not _transition_to(run, "STATE_FAULT"):
            errs.append("RUN не уходит в FAULT при аварии/недостоверном входе")
        if not _transition_to(run, "STATE_IDLE"):
            errs.append("RUN не уходит в IDLE по stop_request")
        fault_case = cases.get("STATE_FAULT", "")
        if _transition_to(fault_case, "STATE_RUN"):
            errs.append("FAULT напрямую в RUN запрещён")
        if _transition_to(fault_case, "STATE_IDLE"):
            errs.append("FAULT напрямую в IDLE запрещён: только reset_request в OFF и новый запуск")
        if _transition_to(fault_case, "STATE_OFF") and not all(
                x in fault_case for x in ("reset_request", "valid", "power_good", "fault")):
            errs.append("FAULT сбрасывается без reset_request/valid/power_good/!fault")
        if re.search(r"\bprocess_(command|confirm|fault)\s*\(", fault_case):
            errs.append("в FAULT вызывается общий process_*: авария держится до явного reset_request")
        switch_pos = update_body.find("switch")
        outputs_pos = update_body.find("outputs->state")
        after_switch = update_body[switch_pos:] if switch_pos >= 0 else ""
        # Предварительная запись до switch безвредна, если после switch оба
        # выхода перезаписаны новым состоянием: поведение определяет финал.
        final_outputs = (
            re.search(r"outputs->state\s*=", after_switch) and
            re.search(r"outputs->output_enabled\s*=", after_switch))
        if outputs_pos >= 0 and switch_pos >= 0 and outputs_pos < switch_pos \
                and not final_outputs:
            errs.append("outputs->state/output_enabled заданы до switch: выход отстанет от нового состояния на один вызов")
        if "output_enabled" not in clean:
            errs.append("output_enabled не задаётся")
        elif not re.search(r"output_enabled\s*=\s*\(?\s*\w*state\w*\s*==\s*STATE_RUN", clean) and \
                clean.count("output_enabled") < 4:
            errs.append("output_enabled задаётся не во всех состояниях/ветках")
    if base == "diagnostics.c":
        if re.search(r"(?m)^diagnostic_log_t\s+\w+\s*;", clean):
            errs.append("журнал диагностики глобальный не static: состояние модуля должно быть закрыто")
        if "diagnostics_record_error" in clean and "count++" in clean and \
                "diagnostics_get_error_count" in clean and "total" not in lower:
            # Не блокируем спорную семантику счётчика здесь: её докажут тесты.
            pass
    if base == "pwm_output.c":
        if "freq" not in lower or "duty" not in lower:
            errs.append("PWM исходник без частоты или скважности")
        if not re.search(r"(clamp|limit|pwm_freq_min|pwm_freq_max|>=|<=)", lower):
            errs.append("PWM исходник без проверки пределов")
    if base == "storage.c" and ("crc" not in lower or "valid" not in lower):
        errs.append("storage без CRC/valid: битые настройки могут примениться")
    if base == "digital_input.c" and ("debounce" not in lower or "valid" not in lower):
        errs.append("digital_input без антидребезга/valid")
    if base == "watchdog_safety.c" and "kick" not in lower:
        errs.append("watchdog без kick из живого цикла")
    return errs
