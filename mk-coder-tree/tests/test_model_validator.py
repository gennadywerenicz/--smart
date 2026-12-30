# -*- coding: utf-8 -*-
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


class ModelValidatorTest(unittest.TestCase):
    def test_3b_python_wrong_calc_rejected(self):
        text = """
App Config Board Tests
CALC pwm_freq_min_hz = 1 Гц = 1000000 Hz
```python
class App:
    def __init__(self):
        self.state = 'RUN'
```
Host-Tests словами, без кода.
"""
        errors = main.model_errors(text, {"done_reason": "length"})
        joined = "\n".join(errors)
        self.assertIn("Python вместо C", joined)
        self.assertIn("CALC частоты врёт", joined)
        self.assertIn("начальное состояние RUN", joined)
        self.assertIn("обрезан лимитом", joined)
        self.assertIn("host-тесты не кодом", joined)

    def test_c_skeleton_shape_accepted(self):
        text = """
### Config/config.h
```c
/* Назначение: пределы PWM. Входы: ТЗ. Выходы: define.
   Безопасное состояние: выход запрещён вне пределов. Почему: нормы одним местом.
   CALC pwm_freq_min_hz = 1 Гц = 1 Hz */
#ifndef CONFIG_H
#define CONFIG_H
/* Нижний край частоты из ТЗ. */
#define PWM_FREQ_MIN_HZ (1)
/* Верхний край частоты из ТЗ. */
#define PWM_FREQ_MAX_HZ (200000)
/* Скважность выше 100% не имеет смысла и запрещена. */
#define PWM_DUTY_MAX_PERCENT (100)
#endif
```
### Board/board_api.h
```c
/* Назначение: контракт платы. Входы: частота и скважность. Выходы: valid.
   Безопасное состояние: false. Почему: драйвер пишет человек по мануалу. */
#ifndef BOARD_API_H
#define BOARD_API_H
#include <stdbool.h>
#include <stdint.h>
/* Пин не назначен до настоящей платы. */
#define BOARD_PIN_PWM BOARD_PIN_UNASSIGNED
/* Выход false означает, что PWM не включён. */
bool board_pwm_apply(uint32_t frequency_hz, uint8_t duty_percent, bool enable);
#endif
```
### Board/board_stub.c
```c
/* Назначение: безопасная заглушка. Входы: команда PWM. Выходы: false.
   Безопасное состояние: выход не включён. Почему: платы в host-тесте нет. */
#include "board_api.h"
/* Заглушка честно возвращает false, а не изображает работу платы. */
bool board_pwm_apply(uint32_t frequency_hz, uint8_t duty_percent, bool enable) {
    /* Параметры намеренно не используются: настоящей платы в host-тесте нет. */
    (void)frequency_hz; (void)duty_percent; (void)enable;
    return false;
}
```
### App/pwm_output.h
```c
/* Назначение: ограничение PWM. Входы: частота и скважность. Выходы: безопасные значения.
   Безопасное состояние: скважность 0 при запрете. Почему: края проверяются до платы. */
#ifndef PWM_OUTPUT_H
#define PWM_OUTPUT_H
#include <stdint.h>
/* Частота ограничивается краями Config. */
uint32_t pwm_clamp_frequency(uint32_t frequency_hz);
/* Скважность ограничивается диапазоном 0..100%. */
uint8_t pwm_clamp_duty(uint8_t duty_percent);
#endif
```
### App/pwm_output.c
```c
/* Назначение: ограничение PWM. Входы: запрос. Выходы: значение в пределах Config.
   Безопасное состояние: минимум частоты и 0% при выходе за край. Почему: плата не получает мусор. */
#include "pwm_output.h"
#include "config.h"
/* Частота ниже минимума поднимается до безопасного края ТЗ. */
uint32_t pwm_clamp_frequency(uint32_t frequency_hz) {
    if (frequency_hz < PWM_FREQ_MIN_HZ) return PWM_FREQ_MIN_HZ;
    if (frequency_hz > PWM_FREQ_MAX_HZ) return PWM_FREQ_MAX_HZ;
    return frequency_hz;
}
/* Скважность ограничивается сверху; 0% остаётся безопасным краем. */
uint8_t pwm_clamp_duty(uint8_t duty_percent) {
    if (duty_percent > PWM_DUTY_MAX_PERCENT) return PWM_DUTY_MAX_PERCENT;
    return duty_percent;
}
```
### Tests/test_app.c
```c
/* Назначение: host-тесты краёв. Входы: значения PWM. Выходы: assert.
   Безопасное состояние: тест не включает железо. Почему: края ловятся до стенда. */
#include <assert.h>
#include "pwm_output.h"
/* Края частоты проверяются до подключения платы. */
int main(void) {
    /* Ноль и превышение не должны уходить в плату как есть. */
    assert(pwm_clamp_frequency(0) == 1);
    assert(pwm_clamp_frequency(1) == 1);
    assert(pwm_clamp_frequency(200000) == 200000);
    assert(pwm_clamp_frequency(300000) == 200000);
    assert(pwm_clamp_duty(0) == 0);
    assert(pwm_clamp_duty(100) == 100);
    assert(pwm_clamp_duty(255) == 100);
    return 0;
}
```
"""
        self.assertEqual(main.model_errors(text, {"done_reason": "stop"}, compile_check=True), [])

    def test_v24_shallow_skeleton_rejected(self):
        text = """
App/config.h Config/config.h Board/board.h Tests/test_app.c
### Config/config.h
```c
// Конфигурационные параметры приложения
#define PWM_FREQ_MIN_HZ 1
#define PWM_FREQ_MAX_HZ 200000
```
### Board/board.h
```c
// Заглушки для платы
#define BOARD_PIN_UNASSIGNED (-1)
void start_watchdog(void);
void stop_watchdog(void);
```
### App/state_machine.c
```c
#include "state_machine.h"
static int current_state;
void app_loop(void) {
    switch (current_state) {
        case FAULT:
            // Обработка аварии
            if (is_fault_resolved()) current_state = RUN;
            break;
    }
}
int command_received(void) { // Логика обработки команды
    return 0;
}
int is_fault(void) { // Логика проверки аварии
    return 0;
}
int is_fault_resolved(void) { // Логика проверки разрешения аварии
    return 0;
}
void set_pwm_output(int duty) { // Логика установки скважности PWM
    write_pwm_output(duty);
}
void log_error(int code) { // Логика записи ошибки
    // Пример: сохранение ошибки в память
}
void set_hmi_state(int state, int fault) {
    if (fault) { // Индикация аварии
    } else { // Индикация нормального состояния
    }
}
```
### Tests/test_app.c
```c
#include <assert.h>
#include "app.h"
int main(void) { assert(current_state == 1); // Добавьте другие тесты
    return 0; }
```
"""
        joined = "\n".join(main.model_errors(text, {"done_reason": "stop"}))
        self.assertIn("дубль файла/заголовка", joined)
        self.assertIn("нет Board/board_stub.c", joined)
        self.assertIn("команда/авария/питание константой", joined)
        self.assertIn("FAULT напрямую в RUN", joined)
        self.assertIn("остановка watchdog", joined)
        self.assertIn("PWM без частоты", joined)
        self.assertIn("нет расчётов CALC", joined)
        self.assertIn("host-тестов мало", joined)

    def test_system_files_and_file_plan(self):
        state = {"title": "PWM", "params": {
                    "pwm_freq_min_hz": {"value": 1, "unit": "Гц", "question": "Минимум"},
                    "pwm_freq_max_hz": {"value": 200000, "unit": "Гц", "question": "Максимум"}},
                 "bricks": {"pwm_output": {"approved": 0},
                            "storage": {"approved": 0},
                            "digital_input": {"approved": 0}}}
        files = main.system_model_files(state)
        self.assertIn("#define PWM_FREQ_MAX_HZ (200000)", files["Config/config.h"])
        self.assertIn("CALC pwm_period_min_s", files["Config/config.h"])
        self.assertIn("board_storage_read", files["Board/board_api.h"])
        self.assertIn("board_digital_input_read", files["Board/board_stub.c"])
        self.assertIn("pwm_output_apply", files["App/pwm_output.h"])
        self.assertIn("storage_crc16", files["App/storage.h"])
        self.assertIn("digital_input_update", files["App/digital_input.h"])
        plan = [x["path"] for x in main.model_file_plan(state)]
        self.assertEqual(plan[-2:], ["App/app.c", "Tests/test_app.c"])
        self.assertIn("App/storage.c", plan)
        self.assertNotIn("App/pwm_output.h", plan)
        self.assertNotIn("App/storage.h", plan)
        self.assertNotIn("App/digital_input.h", plan)

    def test_run_model_files_repairs_one_file_and_resumes(self):
        import json, tempfile
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "examples", "pwm-generator-auto", "state.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        answers = iter([
            "```c\nvoid bad(void) {}\n```",
            """#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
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
    enabled_state = board_pwm_apply(command.frequency_hz, command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
"""])
        old = main.ollama_generate
        main.ollama_generate = lambda prompt, model, ctx, predict: (
            next(answers), {"done_reason": "stop"})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False)
                rc = main.cmd_run_model_files(
                    tmp, "qwen2.5-coder:7b", only="App/pwm_output.c")
                self.assertEqual(rc, 0)
                self.assertTrue(os.path.exists(os.path.join(
                    tmp, "MODEL-FILES", "App", "pwm_output.c")))
                self.assertTrue(os.path.exists(os.path.join(
                    tmp, "MODEL-FILES", "rejected", "App", "pwm_output.c.attempt1")))
        finally:
            main.ollama_generate = old

    def test_packet_echo_and_empty_app_rejected(self):
        text = "Утверждённые кирпичи\n" + ("пересказ пакета\n" * 200) + """
```c
void app_init() {
    // Инициализация
}
void app_loop() {
}
```
"""
        joined = "\n".join(main.model_errors(text, {"done_reason": "length"}))
        self.assertIn("пересказала пакет", joined)
        self.assertIn("пустые app_init/app_loop", joined)

    def test_placeholder_skeleton_without_comments_rejected(self):
        text = """
App/state_machine.c Config/config.h Board/board.h Tests/test_state_machine.c
#define BOARD_PIN_PWM BOARD_PIN_UNASSIGNED
void enable_pwm(void) { // Enable PWM output
}
void disable_pwm(void) { // Disable PWM output
}
void init_hmi(void) { // Initialize HMI
}
void test_pwm(void) { assert(is_pwm_enabled()); // Placeholder
}
Everything is implemented.
"""
        joined = "\n".join(main.model_errors(text, {"done_reason": "stop"}))
        self.assertIn("Placeholder", joined)
        self.assertIn("пустых тел функций", joined)
        self.assertIn("нет русских комментариев", joined)
        self.assertIn("ложное заявление", joined)

    def test_interrupted_run_rejected(self):
        joined = "\n".join(main.model_errors("App/ Config/ Board/ Tests/",
                                             {"done_reason": "interrupted"}))
        self.assertIn("остановлен владельцем", joined)

    def test_small_models_get_larger_answer_budget(self):
        self.assertEqual(main.model_defaults("qwen2.5-coder:3b"), (6144, 2048))
        self.assertEqual(main.model_defaults("qwen2.5-coder:7b"), (6144, 2048))
        self.assertEqual(main.model_defaults("qwen2.5-coder:14b"), (4096, 1024))


if __name__ == "__main__":
    unittest.main()


class LiveV26RegressionTest(unittest.TestCase):
    def test_diagnostics_missing_own_header_is_mechanically_fixed(self):
        from mktree import modelcheck
        code = '#include "config.h"\nbool diagnostics_is_fault_active(void) { return false; }\n'
        fixed = modelcheck.normalize_code(
            "App/diagnostics.c", code, ["App/diagnostics.h", "Config/config.h"])
        self.assertIn('#include "App/diagnostics.h"', fixed)
        self.assertIn('#include <stdbool.h>', fixed)
        self.assertEqual(modelcheck.file_errors(
            "App/diagnostics.c", fixed, ["App/diagnostics.h", "Config/config.h"]), [])

    def test_state_machine_switch_by_command_and_auto_fault_rejected(self):
        from mktree import modelcheck
        code = """
#include "state_machine.h"
void state_machine_update(Inputs inputs, Outputs *outputs) {
    switch (inputs.command) {
        case STATE_FAULT:
            outputs->current_state = STATE_IDLE;
            outputs->output_enabled = false;
            break;
        default:
            outputs->current_state = STATE_IDLE;
            outputs->output_enabled = false;
            break;
    }
}
"""
        joined = "\n".join(modelcheck.file_errors(
            "App/state_machine.c", code, ["App/state_machine.h"]))
        self.assertIn("switch по command", joined)
        self.assertIn("FAULT напрямую в IDLE", joined)

    def test_live_v27_recursive_state_machine_rejected_by_real_reasons(self):
        from mktree import modelcheck
        code = """
#include "state_machine.h"
static State current_state = STATE_OFF;
static void set_state(State new_state) {
    current_state = new_state;
    Outputs outputs = {new_state, new_state == STATE_RUN};
    board_hmi_show((uint8_t)new_state, new_state == STATE_FAULT);
    state_machine_update((Inputs){0}, &outputs);
}
static void process_command(Inputs inputs) {
    if (inputs.valid && inputs.command == 0x01 && current_state == STATE_IDLE) {
        set_state(STATE_RUN);
    }
}
void state_machine_update(Inputs inputs, Outputs *outputs) {
    switch (current_state) {
        case STATE_IDLE: process_command(inputs); break;
        case STATE_RUN: process_command(inputs); break;
        case STATE_CONFIRM: process_command(inputs); break;
        case STATE_FAULT: process_command(inputs); break;
        case STATE_OFF: set_state(STATE_IDLE); break;
    }
    outputs->current_state = current_state;
    outputs->output_enabled = current_state == STATE_RUN;
}
"""
        joined = "\n".join(modelcheck.file_errors(
            "App/state_machine.c", code, ["App/state_machine.h"]))
        self.assertIn("рекурсия", joined)
        self.assertIn("выдуманные коды command", joined)
        self.assertIn("OFF сам уходит в IDLE", joined)
        self.assertIn("общий process_", joined)
        self.assertNotIn("output_enabled задаётся не во всех", joined)

    def test_system_state_contract_and_good_state_machine_accepted(self):
        from mktree import modelcheck
        state = {"title": "PWM", "params": {},
                 "bricks": {"state_machine": {"approved": 0}}}
        files = main.system_model_files(state)
        self.assertIn("reset_request", files["App/state_machine.h"])
        self.assertNotIn("App/state_machine.h",
                         [x["path"] for x in main.model_file_plan(state)])
        code = """
#include "state_machine.h"
static state_machine_state_t current_state = STATE_OFF;
void state_machine_init(void) { current_state = STATE_OFF; }
state_machine_state_t state_machine_get_state(void) { return current_state; }
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs) {
    bool ready = inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault;
    switch (current_state) {
        case STATE_OFF:
            if (inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault)
                current_state = STATE_IDLE;
            break;
        case STATE_IDLE:
            if (inputs.fault || !inputs.valid || !inputs.power_good)
                current_state = STATE_FAULT;
            else if (ready && inputs.start_request && !inputs.stop_request)
                current_state = STATE_CONFIRM;
            break;
        case STATE_CONFIRM:
            if (inputs.fault || !inputs.valid || !inputs.power_good || !inputs.command_valid)
                current_state = STATE_FAULT;
            else if (inputs.stop_request || !inputs.start_request)
                current_state = STATE_IDLE;
            else if (inputs.confirm && inputs.valid && inputs.power_good &&
                     inputs.command_valid && !inputs.fault)
                current_state = STATE_RUN;
            break;
        case STATE_RUN:
            if (inputs.fault || !inputs.valid || !inputs.power_good || !inputs.command_valid)
                current_state = STATE_FAULT;
            else if (inputs.stop_request)
                current_state = STATE_IDLE;
            break;
        case STATE_FAULT:
            if (inputs.reset_request && inputs.valid && inputs.power_good && !inputs.fault)
                current_state = STATE_OFF;
            break;
    }
    outputs->state = current_state;
    outputs->output_enabled = (current_state == STATE_RUN);
}
"""
        self.assertEqual(modelcheck.file_errors(
            "App/state_machine.c", code, ["App/state_machine.h"]), [])

    def test_live_7b_state_machine_errors_named_at_once(self):
        from mktree import modelcheck
        code = """
#include "state_machine.h"
static state_machine_state_t current_state = STATE_OFF;
void state_machine_init(void) { current_state = STATE_OFF; }
state_machine_state_t state_machine_get_state(void) { return current_state; }
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs) {
    outputs->state = current_state;
    outputs->output_enabled = (current_state == STATE_RUN);
    switch (current_state) {
        case STATE_OFF:
            if (inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault)
                current_state = STATE_IDLE;
            break;
        case STATE_IDLE:
            if (inputs.start_request) current_state = STATE_CONFIRM;
            break;
        case STATE_CONFIRM:
            if (inputs.confirm && !inputs.stop_request)
                current_state = STATE_RUN;
            break;
        case STATE_RUN:
            if (inputs.stop_request) current_state = STATE_IDLE;
            else if (inputs.fault || !inputs.valid || !inputs.power_good || !inputs.command_valid)
                current_state = STATE_FAULT;
            break;
        case STATE_FAULT:
            if (inputs.reset_request && inputs.valid && inputs.power_good && !inputs.fault)
                current_state = STATE_OFF;
            break;
    }
}
"""
        joined = "\n".join(modelcheck.file_errors(
            "App/state_machine.c", code, ["App/state_machine.h"]))
        self.assertIn("IDLE->CONFIRM без", joined)
        self.assertIn("CONFIRM->RUN без", joined)
        self.assertIn("CONFIRM не возвращается в IDLE", joined)
        self.assertIn("outputs->state/output_enabled заданы до switch", joined)


class ArchitectureFirstTest(unittest.TestCase):
    def test_architecture_must_cover_bricks_files_and_joints(self):
        from mktree import modelcheck
        state = {"bricks": {"state_machine": {}, "pwm_output": {},
                            "diagnostics": {}}}
        planned = ["App/state_machine.c", "App/pwm_output.c",
                   "App/diagnostics.c", "Config/config.h"]
        bad = "# Архитектура\nstate_machine\n"
        joined = "\n".join(modelcheck.architecture_errors(bad, state, planned))
        self.assertIn("нет раздела: Дерево файлов", joined)
        self.assertIn("не покрывает кирпич pwm_output", joined)
        self.assertIn("pwm_command_source", joined)
        good = "\n".join([
            "# Архитектура", "## Дерево файлов", *planned,
            "## Модули", "state_machine pwm_output diagnostics",
            "## Интерфейсы и стыки", "pwm_command_source diagnostics_writer",
            "## Поток данных и состояний", "OFF IDLE CONFIRM RUN FAULT",
            "## Расчёты и ТАУ", "период и скважность из Config",
            "## Тесты", "host-тесты каждого модуля",
            "## Границы системы", "пины и драйвер платы задаёт владелец",
            "Ответственность, входы, выходы и безопасное состояние каждого "
            "модуля описаны отдельно; авария запрещает выход, reset ведёт в OFF. " * 12])
        self.assertEqual(modelcheck.architecture_errors(good, state, planned), [])
        tree_good = good.replace(
            "\n".join(planned),
            "App/\n├── state_machine.c\n├── pwm_output.c\n└── diagnostics.c\n"
            "Config/\n└── config.h")
        self.assertEqual(
            modelcheck.architecture_errors(tree_good, state, planned), [])

    def test_7b_architecture_basis_gets_system_joint_decisions(self):
        import main
        from mktree import modelcheck
        state = {
            "bricks": {"state_machine": {}, "pwm_output": {},
                       "diagnostics": {}},
            "path": [
                {"node": "pwm_command_source", "choice": "stored_settings"},
                {"node": "diagnostics_writer", "choice": "app"},
            ],
            "params": {},
        }
        planned = ["App/state_machine.c", "App/pwm_output.c",
                   "App/diagnostics.c", "Config/config.h"]
        basis = "\n".join([
            "# Архитектура", "## Дерево файлов",
            "App/", "├── state_machine.c", "├── pwm_output.c",
            "└── diagnostics.c", "Config/", "└── config.h",
            "## Модули", "state_machine pwm_output diagnostics",
            "## Интерфейсы и стыки", "pwm_command_source diagnostics_writer",
            "сохранённые настройки",
            "## Поток данных и состояний", "OFF IDLE CONFIRM RUN FAULT",
            "## Расчёты и ТАУ", "безопасное состояние: частота = 0 Гц, скважность = 0%",
            "## Тесты", "host-тесты каждого модуля",
            "## Границы системы", "пины и драйвер платы задаёт владелец",
            "Ответственность, входы, выходы и безопасное состояние каждого "
            "модуля описаны отдельно. " * 12])
        raw_errors = modelcheck.architecture_errors(basis, state, planned)
        self.assertEqual(raw_errors, [
            "архитектура не записала: diagnostics пишет только App"])
        patched = main._architecture_with_system_decisions(basis, state)
        self.assertIn("diagnostics пишет только App", patched)
        self.assertIn("выход запрещён", patched)
        self.assertEqual(
            modelcheck.architecture_errors(patched, state, planned), [])

    def test_repair_packet_is_small_and_does_not_embed_previous_file(self):
        import main
        state = {"title": "Генератор", "params": {},
                 "bricks": {"state_machine": {"approved": 0}}}
        accepted = main.system_model_files(state)
        item = {"path": "App/state_machine.c", "brick": "state_machine",
                "kind": "source"}
        previous = "PREVIOUS_BAD_CODE_MARKER " * 200
        prompt = main._file_prompt(
            state, item, accepted, ["App/state_machine.c"],
            errors=["RUN не уходит в IDLE по stop_request",
                    "outputs->state/output_enabled заданы до switch"],
            previous=previous, architecture="ARCHITECTURE_MARKER " * 200)
        self.assertNotIn("PREVIOUS_BAD_CODE_MARKER", prompt)
        self.assertNotIn("ARCHITECTURE_MARKER", prompt)
        self.assertIn("ready && stop_request -> IDLE", prompt)
        self.assertIn("ready без confirm и stop -> CONFIRM (удержание)", prompt)
        self.assertNotIn("CONFIRM без confirm или при stop_request -> IDLE", prompt)
        self.assertIn("только ПОСЛЕ switch", prompt)
        self.assertLess(len(prompt), 6000)
        first_prompt = main._file_prompt(
            state, item, accepted, ["App/state_machine.c"],
            architecture="App/state_machine.c модуль состояний\n" * 100)
        self.assertLess(len(first_prompt), 6000)
        self.assertIn("ready без confirm и stop -> CONFIRM (удержание)", first_prompt)
        self.assertIn("STATE_RUN", first_prompt)
        self.assertIn("void state_machine_update(state_machine_inputs_t inputs,", first_prompt)
        self.assertIn("inputs по значению, не указатель", first_prompt)
        self.assertNotIn("board_api.h", first_prompt)
        self.assertNotIn("модуль состояний", first_prompt)
        from mktree import modelcheck
        stripped = modelcheck.normalize_code(
            "App/state_machine.c",
            '#include "state_machine.h"\n#include "power_input.h"\n#include "hmi.h"\n',
            ["App/state_machine.h"])
        self.assertNotIn("power_input.h", stripped)
        self.assertNotIn("hmi.h", stripped)

    def test_outputs_rewritten_after_switch_and_duplicate_typedefs(self):
        from mktree import modelcheck
        code = """
#include "config.h"
typedef enum { STATE_OFF, STATE_IDLE, STATE_CONFIRM, STATE_RUN, STATE_FAULT }
    state_machine_state_t;
typedef struct { bool valid; } state_machine_inputs_t;
static state_machine_state_t current_state = STATE_OFF;
void state_machine_init(void) { current_state = STATE_OFF; }
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs) {
    outputs->output_enabled = false;
    outputs->state = current_state;
    switch (current_state) {
        case STATE_OFF:
            if (inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault)
                current_state = STATE_IDLE;
            break;
        case STATE_IDLE:
            if (inputs.start_request && inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault)
                current_state = STATE_CONFIRM;
            break;
        case STATE_CONFIRM:
            if (inputs.confirm && inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault && !inputs.stop_request)
                current_state = STATE_RUN;
            else if (!inputs.confirm || inputs.stop_request)
                current_state = STATE_IDLE;
            break;
        case STATE_RUN:
            if (inputs.stop_request) current_state = STATE_IDLE;
            else if (inputs.fault || !inputs.valid || !inputs.power_good || !inputs.command_valid)
                current_state = STATE_FAULT;
            break;
        case STATE_FAULT:
            if (inputs.reset_request && inputs.valid && inputs.power_good && !inputs.fault)
                current_state = STATE_OFF;
            break;
    }
    outputs->state = current_state;
    outputs->output_enabled = (current_state == STATE_RUN);
}
state_machine_state_t state_machine_get_state(void) { return current_state; }
"""
        normalized = modelcheck.normalize_code(
            "App/state_machine.c", code, ["App/state_machine.h"])
        self.assertNotIn("typedef enum", normalized)
        self.assertNotIn("typedef struct", normalized)
        self.assertIn('#include "App/state_machine.h"', normalized)
        errors = modelcheck.file_errors(
            "App/state_machine.c", normalized, ["App/state_machine.h"])
        self.assertNotIn(
            "outputs->state/output_enabled заданы до switch", "\n".join(errors))


class ContractsBehaviorTest(unittest.TestCase):
    def _accepted(self):
        state = {"title": "PWM",
                 "params": {
                     "pwm_freq_min_hz": {"value": 1, "unit": "Гц", "question": "Минимум"},
                     "pwm_freq_max_hz": {"value": 200000, "unit": "Гц", "question": "Максимум"}},
                 "bricks": {bid: {"approved": 0} for bid in (
                     "state_machine", "pwm_output", "diagnostics", "storage",
                     "digital_input")}}
        return main.system_model_files(state)

    def test_contract_headers_are_system_owned(self):
        accepted = self._accepted()
        for path in ("App/state_machine.h", "App/pwm_output.h",
                     "App/diagnostics.h", "App/storage.h",
                     "App/digital_input.h", "App/app.h"):
            self.assertIn(path, accepted)
        state = {"title": "PWM", "params": {},
                 "bricks": {bid: {"approved": 0} for bid in (
                     "state_machine", "pwm_output", "diagnostics", "storage",
                     "digital_input")}}
        plan = [x["path"] for x in main.model_file_plan(state)]
        for path in ("App/state_machine.h", "App/pwm_output.h",
                     "App/diagnostics.h", "App/storage.h",
                     "App/digital_input.h", "App/app.h"):
            self.assertNotIn(path, plan)

    def test_behavior_rejects_wrong_pwm_semantics(self):
        accepted = self._accepted()
        code = """
#include "pwm_output.h"
static bool enabled_state;
void pwm_output_init(void) { enabled_state = false; }
uint32_t pwm_output_clamp_frequency(uint32_t frequency_hz) { return frequency_hz; }
uint8_t pwm_output_clamp_duty(uint8_t duty_percent) { return duty_percent; }
bool pwm_output_apply(pwm_output_command_t command) {
    enabled_state = command.enabled;
    return true;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
"""
        errors = main._behavior_errors("App/pwm_output.c", code, accepted)
        joined = "\n".join(errors)
        self.assertIn("поведенческий тест файла упал", joined)
        self.assertIn("частота ниже минимума", joined)
        self.assertIn("недостоверная команда", joined)

    def test_behavior_accepts_contract_implementations(self):
        accepted = self._accepted()
        cases = {
            "App/pwm_output.c": """
#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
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
    enabled_state = board_pwm_apply(command.frequency_hz, command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
""",
            "App/diagnostics.c": """
#include "diagnostics.h"
static uint32_t count_state;
static uint16_t last_code_state;
static uint32_t last_time_state;
void diagnostics_init(void) { diagnostics_clear(); }
void diagnostics_record(uint16_t code, uint32_t now_ms) {
    if (count_state != UINT32_MAX) count_state++;
    last_code_state = code; last_time_state = now_ms;
}
uint32_t diagnostics_count(void) { return count_state; }
uint16_t diagnostics_last_code(void) { return last_code_state; }
uint32_t diagnostics_last_time_ms(void) { return last_time_state; }
bool diagnostics_has_fault(void) { return last_code_state != DIAGNOSTICS_CODE_OK; }
void diagnostics_clear(void) {
    count_state = 0; last_code_state = DIAGNOSTICS_CODE_OK; last_time_state = 0;
}
""",
            "App/storage.c": """
#include "storage.h"
#include "board_api.h"
uint16_t storage_crc16(const uint8_t *data, size_t length) {
    uint16_t crc = 0xFFFFu;
    if (!data) return crc;
    for (size_t i = 0; i < length; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; bit++)
            crc = (crc & 0x8000u) ? (uint16_t)((crc << 1) ^ 0x1021u)
                                  : (uint16_t)(crc << 1);
    }
    return crc;
}
bool storage_record_valid(const uint8_t *data, size_t length, uint16_t expected_crc) {
    return data && length > 0 && storage_crc16(data, length) == expected_crc;
}
bool storage_save(const uint8_t *data, size_t length) {
    return data && length > 0 && board_storage_write(data, length);
}
bool storage_load(uint8_t *data, size_t length, uint16_t expected_crc) {
    return data && length > 0 && board_storage_read(data, length) &&
           storage_record_valid(data, length, expected_crc);
}
""",
            "App/digital_input.c": """
#include "digital_input.h"
static bool stable_level;
static bool candidate_active;
static bool candidate_level;
static uint32_t candidate_since_ms;
void digital_input_init(bool initial_level) {
    stable_level = initial_level; candidate_active = false;
    candidate_level = initial_level; candidate_since_ms = 0;
}
digital_input_result_t digital_input_update(bool raw_level, bool valid,
                                            uint32_t now_ms,
                                            uint32_t debounce_ms) {
    digital_input_result_t result = {valid, stable_level, false};
    if (!valid) { candidate_active = false; return result; }
    if (raw_level == stable_level) { candidate_active = false; return result; }
    if (!candidate_active || candidate_level != raw_level) {
        candidate_active = true; candidate_level = raw_level;
        candidate_since_ms = now_ms;
    }
    if (debounce_ms == 0 || (uint32_t)(now_ms - candidate_since_ms) >= debounce_ms) {
        stable_level = raw_level; candidate_active = false;
        result.level = stable_level; result.changed = true;
    }
    return result;
}
""",
        }
        for path, code in cases.items():
            self.assertEqual(main._behavior_errors(path, code, accepted), [], path)

    def test_behavior_accepts_app_over_state_contract(self):
        accepted = self._accepted()
        accepted["App/state_machine.c"] = """
#include "state_machine.h"
static state_machine_state_t current_state = STATE_OFF;
void state_machine_init(void) { current_state = STATE_OFF; }
state_machine_state_t state_machine_get_state(void) { return current_state; }
void state_machine_update(state_machine_inputs_t inputs,
                          state_machine_outputs_t *outputs) {
    bool ready = inputs.valid && inputs.power_good && inputs.command_valid && !inputs.fault;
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
            else if (inputs.stop_request || !inputs.start_request)
                current_state = STATE_IDLE;
            else if (inputs.confirm) current_state = STATE_RUN;
            break;
        case STATE_RUN:
            if (!ready) current_state = STATE_FAULT;
            else if (inputs.stop_request) current_state = STATE_IDLE;
            break;
        case STATE_FAULT:
            if (inputs.reset_request && inputs.valid && inputs.power_good && !inputs.fault)
                current_state = STATE_OFF;
            break;
    }
    outputs->state = current_state;
    outputs->output_enabled = (current_state == STATE_RUN);
}
"""
        accepted["App/pwm_output.c"] = """
#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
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
    enabled_state = board_pwm_apply(command.frequency_hz, command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
"""
        accepted["App/diagnostics.c"] = """
#include "diagnostics.h"
static uint32_t count_state;
static uint16_t last_code_state;
static uint32_t last_time_state;
void diagnostics_init(void) { diagnostics_clear(); }
void diagnostics_record(uint16_t code, uint32_t now_ms) {
    if (count_state != UINT32_MAX) count_state++;
    last_code_state = code; last_time_state = now_ms;
}
uint32_t diagnostics_count(void) { return count_state; }
uint16_t diagnostics_last_code(void) { return last_code_state; }
uint32_t diagnostics_last_time_ms(void) { return last_time_state; }
bool diagnostics_has_fault(void) { return last_code_state != DIAGNOSTICS_CODE_OK; }
void diagnostics_clear(void) {
    count_state = 0; last_code_state = DIAGNOSTICS_CODE_OK; last_time_state = 0;
}
"""
        app = """
#include "app.h"
#include "state_machine.h"
#include "board_api.h"
#include "pwm_output.h"
#include "diagnostics.h"
static bool previous_fault;
void app_init(void) {
    board_init_safe();
    state_machine_init();
    pwm_output_init();
    diagnostics_init();
    previous_fault = false;
}
app_outputs_t app_update(app_inputs_t inputs) {
    state_machine_state_t previous_state = state_machine_get_state();
    state_machine_inputs_t sm = {inputs.now_ms, inputs.valid, inputs.power_good,
        inputs.command_valid, inputs.start_request, inputs.stop_request,
        inputs.confirm, inputs.reset_request, inputs.fault};
    state_machine_outputs_t out;
    state_machine_update(sm, &out);
    bool fault = out.state == STATE_FAULT || inputs.fault;
    pwm_output_command_t command = {inputs.pwm_frequency_hz,
        inputs.pwm_duty_percent, out.state == STATE_RUN && !fault, true};
    bool applied = pwm_output_apply(command);
    bool output_enabled = applied && out.state == STATE_RUN && !fault &&
                          pwm_output_is_enabled();
    if (!applied) {
        output_enabled = false;
        fault = true;
    }
    if (fault) board_outputs_safe();
    if (previous_state == STATE_FAULT && out.state == STATE_OFF)
        diagnostics_record(APP_DIAGNOSTIC_RESET, inputs.now_ms);
    else if (fault && !previous_fault)
        diagnostics_record(APP_DIAGNOSTIC_FAULT, inputs.now_ms);
    else if (out.state != previous_state)
        diagnostics_record(APP_DIAGNOSTIC_STATE_CHANGE, inputs.now_ms);
    previous_fault = fault;
    app_outputs_t result = {out.state, output_enabled, fault};
    return result;
}
state_machine_state_t app_get_state(void) { return state_machine_get_state(); }
"""
        self.assertEqual(main._behavior_errors("App/app.c", app, accepted), [])


class BranchesEscalationTest(unittest.TestCase):
    def test_tree_reaches_scope_foc_smps(self):
        from mktree.tree import NODES
        controlled = {c["id"]: c for c in NODES["controlled_object"]["choices"]}
        measured = {c["id"]: c for c in NODES["measured"]["choices"]}
        power = {c["id"]: c for c in NODES["power_source"]["choices"]}
        self.assertIn("foc_motor", controlled["bldc_foc"]["bricks"])
        self.assertIn("oscilloscope_capture", measured["waveform"]["bricks"])
        self.assertIn("smps_power", power["smps"]["bricks"])

    def test_strong_model_only_on_third_attempt(self):
        import json, tempfile
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "examples", "pwm-generator-auto", "state.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        good = """
#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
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
    enabled_state = board_pwm_apply(command.frequency_hz, command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }
"""
        answers = iter(["void bad(void) {}", "void bad2(void) {}", good])
        models = []
        old = main.ollama_generate
        def fake(prompt, model, ctx, predict):
            models.append(model)
            return next(answers), {"done_reason": "stop"}
        main.ollama_generate = fake
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False)
                rc = main.cmd_run_model_files(
                    tmp, "qwen2.5-coder:7b", only="App/pwm_output.c",
                    strong_model="qwen2.5-coder:32b")
                self.assertEqual(rc, 0)
                self.assertEqual(models, ["qwen2.5-coder:7b",
                                          "qwen2.5-coder:7b",
                                          "qwen2.5-coder:32b"])
        finally:
            main.ollama_generate = old


class DefectScoringTest(unittest.TestCase):
    def test_dangerous_variant_loses_to_many_minor_defects(self):
        dangerous = {"code": "bad", "attempt": 3,
                     "errors": ["CONFIRM->RUN без confirm/valid/power_good/command_valid/!fault/!stop_request"]}
        minor = {"code": "ok", "attempt": 1,
                 "errors": ["комментариев мало"] * 10}
        self.assertIs(main._select_candidate([dangerous, minor]), minor)
        self.assertEqual(main._defect_weight(dangerous["errors"][0]), 100)

    def test_bad_file_is_selected_with_defects_not_blocked(self):
        import json, tempfile
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "examples", "pwm-generator-auto", "state.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        old = main.ollama_generate
        main.ollama_generate = lambda prompt, model, ctx, predict: (
            "void bad(void) {}", {"done_reason": "stop"})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False)
                rc = main.cmd_run_model_files(
                    tmp, "qwen2.5-coder:7b", only="App/pwm_output.c")
                self.assertEqual(rc, 0)
                self.assertTrue(os.path.exists(
                    os.path.join(tmp, "MODEL-FILES", "App", "pwm_output.c")))
                defects = open(os.path.join(tmp, "MODEL-FILES", "DEFECTS.md"),
                               encoding="utf-8").read()
                self.assertIn("App/pwm_output.c", defects)
                self.assertIn("к железу нельзя", defects)
        finally:
            main.ollama_generate = old

    def test_run_output_is_written_to_log_file(self):
        import json, tempfile
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "examples", "pwm-generator-auto", "state.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        old = main.ollama_generate
        main.ollama_generate = lambda prompt, model, ctx, predict: (
            "void bad(void) {}", {"done_reason": "stop"})
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False)
                for _ in range(2):
                    self.assertEqual(main.cmd_run_model_files(
                        tmp, "qwen2.5-coder:7b", only="App/pwm_output.c"), 0)
                log = open(os.path.join(tmp, "MODEL-FILES", "RUN-LOG.txt"),
                           encoding="utf-8").read()
                self.assertEqual(log.count("===== ЗАПУСК "), 2)
                self.assertIn("Файл App/pwm_output.c, попытка 1", log)
                self.assertIn("ВЫБРАН лучший вариант App/pwm_output.c", log)
                self.assertIn("===== КОНЕЦ ЗАПУСКА, код 0 =====", log)
        finally:
            main.ollama_generate = old

    def test_v44_prose_after_fence_and_existing_file_is_normalized(self):
        from mktree import modelcheck
        raw = """Вот файл:
```c
#include "digital_input.h"
static const char *label = "русская строка { не проза }";
/* Русский комментарий после кода легитимен. */
void digital_input_init(bool initial_level) { (void)initial_level; }
```
### Пояснения:
1. **Инициализация (`digital_input_init`)** объяснена прозой.
Этот текст не должен попасть в C.
"""
        code = main._strip_code_fence(raw)
        code = modelcheck.normalize_code(
            "App/digital_input.c", code, ["App/digital_input.h"])
        self.assertIn("русская строка", code)
        self.assertIn("Русский комментарий", code)
        self.assertNotIn("Пояснения", code)
        self.assertNotIn("Этот текст", code)

        existing = """#include "pwm_output.h"
bool pwm_output_is_enabled(void) { return false; }

### Примечания:
1. **Функция `pwm_output_is_enabled`** возвращает состояние.
"""
        normalized = modelcheck.normalize_code(
            "App/pwm_output.c", existing, ["App/pwm_output.h"])
        self.assertNotIn("Примечания", normalized)
        self.assertIn("pwm_output_is_enabled", normalized)

    def test_v44_compile_plural_and_compiler_tail_weight_50(self):
        errors = [
            "[compile] синтаксис/типы файла не компилируются:\n"
            "error: безопасное состояние выход запрещён `fault`",
            "синтаксис/типы файла не компилируются:\nerror: stray '`'",
            "[behavior-compile] поведенческий тест файла не компилируется:\n"
            "error: безопасное состояние",
            "[behavior] поведенческий тест файла упал: FAIL RUN",
            "[host-compile] компиляция host-тестов упала:\nerror: выход запрещён",
            "[host-test] host-тесты упали:\nFAIL",
        ]
        for error in errors:
            self.assertEqual(main._defect_weight(error), 50, error)

    def test_v44_compiling_variant_beats_noncompiling_minor(self):
        noncompiling = {
            "code": "bad", "attempt": 3,
            "errors": ["[compile] синтаксис/типы файла не компилируются:\nerror"]}
        compiling = {
            "code": "ok", "attempt": 1,
            "errors": ["пустые ветки if/else", "комментариев мало"]}
        self.assertIs(
            main._select_candidate([noncompiling, compiling]), compiling)
        behavior_bad = {
            "code": "behavior", "attempt": 3,
            "errors": ["[behavior] поведенческий тест файла упал: FAIL"]}
        self.assertIs(
            main._select_candidate([behavior_bad, compiling]), compiling)

    def test_v44_stale_architecture_state_is_cleared(self):
        import json, tempfile
        state = {
            "bricks": {"state_machine": {}, "pwm_output": {},
                       "diagnostics": {}},
            "path": [
                {"node": "pwm_command_source", "choice": "stored_settings"},
                {"node": "diagnostics_writer", "choice": "app"},
            ],
            "params": {},
        }
        planned = ["App/state_machine.c", "App/pwm_output.c",
                   "App/diagnostics.c", "Config/config.h"]
        basis = "\n".join([
            "# Архитектура", "## Дерево файлов",
            "App/", "├── state_machine.c", "├── pwm_output.c",
            "└── diagnostics.c", "Config/", "└── config.h",
            "## Модули", "state_machine pwm_output diagnostics",
            "## Интерфейсы и стыки", "pwm_command_source diagnostics_writer",
            "сохранённые настройки",
            "## Поток данных и состояний", "OFF IDLE CONFIRM RUN FAULT",
            "## Расчёты и ТАУ", "частота = 0 Гц, скважность = 0%",
            "## Тесты", "host-тесты каждого модуля",
            "## Границы системы", "пины и драйвер платы задаёт владелец",
            "Ответственность, входы, выходы и безопасное состояние каждого "
            "модуля описаны отдельно. " * 12])
        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, "MODEL-FILES")
            os.makedirs(root)
            with open(os.path.join(root, "ARCHITECTURE.md"), "w",
                      encoding="utf-8") as f:
                f.write(basis)
            file_state = {"ARCHITECTURE.md": {
                "status": "blocked", "attempts": 2,
                "selected_attempt": 2, "selected_source": "blocked",
                "errors": ["архитектура не записала: diagnostics пишет только App",
                           "архитектура не задала безопасное состояние: выход запрещён"],
                "defects": [{"weight": 20, "text": "old"},
                            {"weight": 100, "text": "old"}],
                "score": 120}}
            state_path = os.path.join(root, "state.json")
            text, rc = main._ensure_architecture(
                state, tmp, root, planned, "qwen2.5-coder:7b", 4096, 1536,
                None, file_state, state_path)
            self.assertEqual(rc, 0)
            self.assertIn("diagnostics пишет только App", text)
            rec = file_state["ARCHITECTURE.md"]
            self.assertEqual(rec["status"], "accepted")
            self.assertEqual(rec["errors"], [])
            self.assertEqual(rec["defects"], [])
            self.assertEqual(rec["score"], 0)
            saved = json.load(open(state_path, encoding="utf-8"))
            self.assertEqual(saved["ARCHITECTURE.md"]["score"], 0)
            main._write_defects(root, file_state)
            defects = open(os.path.join(root, "DEFECTS.md"),
                           encoding="utf-8").read()
            self.assertNotIn("ARCHITECTURE.md", defects)
            self.assertNotIn("120", defects)

    def test_v45_app_prompt_is_small_and_contract_exact(self):
        state = {"title": "Генератор",
                 "params": {
                     "pwm_freq_min_hz": {"value": 1, "unit": "Гц", "question": "Минимум"},
                     "pwm_freq_max_hz": {"value": 20000, "unit": "Гц", "question": "Максимум"}},
                 "bricks": {bid: {"approved": 0} for bid in (
                     "state_machine", "pwm_output", "diagnostics", "hmi",
                     "storage", "digital_input", "watchdog_safety")}}
        accepted = main.system_model_files(state)
        self.assertIn("pwm_frequency_hz", accepted["App/app.h"])
        self.assertIn("pwm_duty_percent", accepted["App/app.h"])
        item = {"path": "App/app.c", "brick": None, "kind": "app_source"}
        prompt = main._file_prompt(
            state, item, accepted,
            sorted(accepted) + ["App/app.c", "Tests/test_app.c"],
            architecture="ARCHITECTURE_MARKER " * 500)
        self.assertLess(len(prompt), 6500)
        self.assertNotIn("ARCHITECTURE_MARKER", prompt)
        self.assertNotIn("storage.h", prompt)
        self.assertIn("inputs.pwm_frequency_hz", prompt)
        self.assertIn("pwm_output_apply(command)", prompt)
        self.assertIn("diagnostics пишет только App", prompt)
        self.assertIn("board_hmi_show", prompt)
        self.assertIn("board_outputs_safe", prompt)

    def test_v45_early_stop_after_good_enough_attempt(self):
        import json, tempfile
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        with open(os.path.join(root, "examples", "pwm-generator-auto", "state.json"),
                  encoding="utf-8") as f:
            state = json.load(f)
        good = """
#include "pwm_output.h"
#include "config.h"
#include "board_api.h"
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
    enabled_state = board_pwm_apply(command.frequency_hz, command.duty_percent, true);
    return enabled_state;
}
bool pwm_output_is_enabled(void) { return enabled_state; }

### Пояснения:
Этот текст после кода система должна отбросить.
"""
        calls = []
        old = main.ollama_generate
        def fake(prompt, model, ctx, predict):
            calls.append(model)
            return good, {"done_reason": "stop"}
        main.ollama_generate = fake
        try:
            with tempfile.TemporaryDirectory() as tmp:
                with open(os.path.join(tmp, "state.json"), "w", encoding="utf-8") as f:
                    json.dump(state, f, ensure_ascii=False)
                self.assertEqual(main.cmd_run_model_files(
                    tmp, "qwen2.5-coder:7b", only="App/pwm_output.c"), 0)
                self.assertEqual(len(calls), 1)
                code = open(os.path.join(
                    tmp, "MODEL-FILES", "App", "pwm_output.c"),
                    encoding="utf-8").read()
                self.assertNotIn("Пояснения", code)
        finally:
            main.ollama_generate = old


class V46ImprovementsTest(unittest.TestCase):
    def _state(self):
        return {"title": "Генератор",
                "params": {
                    "pwm_freq_min_hz": {"value": 1, "unit": "Гц", "question": "Минимум"},
                    "pwm_freq_max_hz": {"value": 20000, "unit": "Гц", "question": "Максимум"}},
                "bricks": {bid: {"approved": 0} for bid in (
                    "state_machine", "pwm_output", "diagnostics", "hmi",
                    "storage", "digital_input", "watchdog_safety")}}

    def _good_app(self):
        return """
#include "App/app.h"
#include "App/state_machine.h"
#include "Board/board_api.h"
#include "App/pwm_output.h"
#include "App/diagnostics.h"
static bool previous_fault;
void app_init(void) {
    board_init_safe(); state_machine_init(); pwm_output_init();
    diagnostics_init(); previous_fault = false;
}
app_outputs_t app_update(app_inputs_t inputs) {
    state_machine_state_t previous_state = state_machine_get_state();
    state_machine_inputs_t sm = {inputs.now_ms, inputs.valid, inputs.power_good,
        inputs.command_valid, inputs.start_request, inputs.stop_request,
        inputs.confirm, inputs.reset_request, inputs.fault};
    state_machine_outputs_t out;
    state_machine_update(sm, &out);
    bool fault = out.state == STATE_FAULT || inputs.fault;
    pwm_output_command_t command = {inputs.pwm_frequency_hz,
        inputs.pwm_duty_percent, out.state == STATE_RUN && !fault, true};
    bool applied = pwm_output_apply(command);
    bool output_enabled = applied && out.state == STATE_RUN && !fault &&
                          pwm_output_is_enabled();
    if (!applied) { output_enabled = false; fault = true; }
    if (fault) board_outputs_safe();
    board_hmi_show((uint8_t)out.state, fault);
    if (previous_state == STATE_FAULT && out.state == STATE_OFF)
        diagnostics_record(APP_DIAGNOSTIC_RESET, inputs.now_ms);
    else if (fault && !previous_fault)
        diagnostics_record(APP_DIAGNOSTIC_FAULT, inputs.now_ms);
    else if (out.state != previous_state)
        diagnostics_record(APP_DIAGNOSTIC_STATE_CHANGE, inputs.now_ms);
    previous_fault = fault;
    app_outputs_t result = {out.state, output_enabled, fault};
    return result;
}
state_machine_state_t app_get_state(void) { return state_machine_get_state(); }
"""

    def test_v46_fewer_unique_behavior_failures_wins(self):
        two = {"code": "two", "attempt": 1, "errors": [
            "[behavior] поведенческий тест файла упал: FAIL один; FAIL два"]}
        sixteen = {"code": "sixteen", "attempt": 3, "errors": [
            "[behavior] поведенческий тест файла упал: " +
            "; ".join("FAIL причина %d" % i for i in range(16))]}
        self.assertEqual(main._behavior_failure_count(two), 2)
        self.assertEqual(main._behavior_failure_count(sixteen), 16)
        self.assertIs(main._select_candidate([sixteen, two]), two)
        self.assertEqual(main._defect_weight(two["errors"][0]), 50)

    def test_v46_fail_dedupe_and_old_state_defects(self):
        import tempfile
        error = ("[behavior] поведенческий тест файла упал: " +
                 "; ".join(["FAIL частые вызовы кандидата"] * 13 +
                           ["FAIL кандидат выдержал debounce"]))
        deduped = main._dedupe_errors([error, error])
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0].count("FAIL частые вызовы кандидата"), 1)
        self.assertIn("×13", deduped[0])
        self.assertEqual(main._behavior_failure_count(deduped), 2)
        with tempfile.TemporaryDirectory() as tmp:
            # Старый state без behavior_failure_count не ломается.
            file_state = {"App/digital_input.c": {
                "status": "selected_with_defects", "selected_source": "attempt3",
                "selected_attempt": 3, "errors": [error]}}
            main._write_defects(tmp, file_state)
            defects = open(os.path.join(tmp, "DEFECTS.md"), encoding="utf-8").read()
            self.assertEqual(defects.count("FAIL частые вызовы кандидата"), 1)
            self.assertIn("×13", defects)
            self.assertIn("уникальных провалов поведения: 2", defects)

    def test_v46_app_behavior_uses_reference_dependencies(self):
        accepted = main.system_model_files(self._state())
        # Реальные зависимости заведомо дефектны: app.c за них не наказываем.
        accepted["App/state_machine.c"] = "void broken_state(void) {}\n"
        accepted["App/pwm_output.c"] = "void broken_pwm(void) {}\n"
        accepted["App/diagnostics.c"] = "void broken_diag(void) {}\n"
        self.assertEqual(
            main._behavior_errors("App/app.c", self._good_app(), accepted), [])

    def test_v46_app_behavior_still_catches_own_defects(self):
        accepted = main.system_model_files(self._state())
        bad = self._good_app().replace(
            "inputs.pwm_frequency_hz", "PWM_FREQ_MIN_HZ").replace(
            "inputs.pwm_duty_percent", "50")
        bad = bad.replace(
            "if (!applied) { output_enabled = false; fault = true; }",
            "if (!applied) { output_enabled = true; fault = false; }")
        bad = bad.replace(
            "else if (out.state != previous_state)",
            "else if (true)")
        from mktree import modelcheck
        bad = modelcheck.normalize_code(
            "App/app.c", bad, sorted(accepted) + ["App/app.c"], accepted)
        errors = main._behavior_errors("App/app.c", bad, accepted)
        joined = "\n".join(errors)
        self.assertIn("app RUN изменение скважности", joined)
        self.assertIn("app отказ платы PWM", joined)
        self.assertIn("diagnostics без дубля", joined)

    def test_v46_mechanical_system_includes(self):
        from mktree import modelcheck
        planned = ["App/pwm_output.h", "Config/config.h", "Board/board_api.h"]
        code = """/* Ведущий комментарий сохранить. */
bool pwm_output_is_enabled(void) {
    uint8_t duty_percent = 50;
    return PWM_FREQ_MAX_HZ > PWM_FREQ_MIN_HZ &&
           board_pwm_apply(PWM_FREQ_MIN_HZ, duty_percent, true);
}
"""
        fixed = modelcheck.normalize_code("App/pwm_output.c", code, planned)
        self.assertTrue(fixed.startswith("/* Ведущий комментарий сохранить. */"))
        self.assertIn('#include "Config/config.h"', fixed)
        self.assertIn('#include "Board/board_api.h"', fixed)
        self.assertIn('#include "App/pwm_output.h"', fixed)
        self.assertEqual(fixed.count("config.h"), 1)
        self.assertEqual(fixed.count("board_api.h"), 1)
        # Эквивалентная короткая форма не дублируется папковой.
        equivalent = '#include "config.h"\n#include "Config/config.h"\n' + code
        fixed2 = modelcheck.normalize_code("App/pwm_output.c", equivalent, planned)
        self.assertEqual(fixed2.count("config.h"), 1)
        # Локальный define не тянет Config и не создаёт переопределение.
        local = "#define PWM_FREQ_MAX_HZ (10)\nbool x(void) { return PWM_FREQ_MAX_HZ > 1; }\n"
        self.assertNotIn("config.h", modelcheck.normalize_code(
            "App/pwm_output.c", local, planned))
        # Незапланированный заголовок по символу не добавляется.
        self.assertNotIn("board_api.h", modelcheck.normalize_code(
            "App/pwm_output.c", code, ["App/pwm_output.h", "Config/config.h"]))
        # Чистая логика: board_* ошибка логики, Board механически не добавляем.
        state_code = '#include "state_machine.h"\nvoid x(void) { board_hmi_show(0, false); }\n'
        fixed_state = modelcheck.normalize_code(
            "App/state_machine.c", state_code,
            ["App/state_machine.h", "Board/board_api.h"])
        self.assertNotIn("board_api.h", fixed_state)
        # Контрактные символы App тянут только запланированные заголовки.
        app_code = "void x(void) { pwm_output_init(); diagnostics_init(); }\n"
        fixed_app = modelcheck.normalize_code(
            "App/app.c", app_code,
            ["App/app.h", "App/pwm_output.h", "App/diagnostics.h"])
        self.assertIn('#include "App/pwm_output.h"', fixed_app)
        self.assertIn('#include "App/diagnostics.h"', fixed_app)
        self.assertIn('#include "App/app.h"', fixed_app)
        # Папковый запланированный путь валиден, незапланированный нет.
        self.assertEqual(modelcheck.file_errors(
            "App/pwm_output.c", fixed, planned), [])
        bad_path = '#include "Elsewhere/config.h"\nbool x(void) { return true; }\n'
        self.assertIn("незапланированным путём", "\n".join(
            modelcheck.file_errors("App/pwm_output.c", bad_path, planned)))

    def test_v46_normalized_pwm_without_includes_passes_behavior(self):
        from mktree import modelcheck
        accepted = main.system_model_files(self._state())
        planned = sorted(accepted) + ["App/pwm_output.c"]
        code = """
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
"""
        fixed = modelcheck.normalize_code(
            "App/pwm_output.c", code, planned, accepted)
        self.assertIn('#include "Config/config.h"', fixed)
        self.assertEqual(main._candidate_errors(
            "App/pwm_output.c", fixed, accepted, planned), [])

    def test_v46_truth_tables_and_packet_sizes(self):
        state = self._state()
        accepted = main.system_model_files(state)
        planned = sorted(accepted) + [x["path"] for x in main.model_file_plan(state)]
        prompts = {}
        for brick in ("state_machine", "pwm_output", "digital_input"):
            item = {"path": "App/%s.c" % brick, "brick": brick, "kind": "source"}
            prompts[brick] = main._file_prompt(state, item, accepted, planned)
        prompts["app"] = main._file_prompt(
            state, {"path": "App/app.c", "brick": None, "kind": "app_source"},
            accepted, planned)
        self.assertIn("CONFIRM: !ready -> FAULT", prompts["state_machine"])
        self.assertIn("ready без confirm и stop -> CONFIRM (удержание)",
                      prompts["state_machine"])
        self.assertIn("FAULT: reset_request", prompts["state_machine"])
        self.assertIn("return false, is_enabled=false", prompts["pwm_output"])
        self.assertIn("valid && !enabled", prompts["pwm_output"])
        self.assertIn("return = результат платы", prompts["pwm_output"])
        self.assertIn("candidate_since НЕ сбрасывать", prompts["digital_input"])
        self.assertIn("debounce_ms=0", prompts["digital_input"])
        self.assertIn("!valid -> {valid=false", prompts["digital_input"])
        self.assertIn("Таблица App:", prompts["app"])
        self.assertIn("RUN и плата отказала", prompts["app"])
        self.assertLess(len(prompts["state_machine"]), 3500)
        self.assertLess(len(prompts["pwm_output"]), 4000)
        self.assertLess(len(prompts["digital_input"]), 2800)
        self.assertLess(len(prompts["app"]), 6000)
        repair = main._file_prompt(
            state, {"path": "App/digital_input.c", "brick": "digital_input",
                    "kind": "source"}, accepted, planned,
            errors=["[behavior] поведенческий тест файла упал: " +
                    "; ".join(["FAIL частые вызовы"] * 13)])
        self.assertEqual(repair.count("FAIL частые вызовы"), 1)
        self.assertIn("×13", repair)
