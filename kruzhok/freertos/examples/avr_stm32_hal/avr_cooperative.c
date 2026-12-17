/* АВР (автоматический ввод резерва): кооперативный планировщик на STM32.
 *
 * Идея первой ступеньки лестницы: не блокируй, проверяй время.
 * Вместо delay-задержек каждая работа запускается по миллисекундному
 * тику HAL_GetTick() (SysTick), а главный цикл никогда не ждёт.
 *
 * Это учебный каркас конечного автомата, а не готовый контроллер АВР:
 * измерение напряжения/частоты, драйверы контакторов, аппаратная
 * взаимная блокировка, защиты и нормы берутся из конкретного проекта.
 * Программная блокировка ниже не заменяет аппаратную.
 */
#include "board_config.h"
#include <stddef.h>

typedef enum {
    AVR_STATE_INIT = 0,        /* оба контактора выключены, ждём валидных данных */
    AVR_STATE_ON_MAIN,         /* нагрузка на основном вводе */
    AVR_STATE_WAIT_RESERVE,    /* основной потерян, ждём готовность резерва */
    AVR_STATE_ON_RESERVE,      /* нагрузка на резерве */
    AVR_STATE_WAIT_MAIN_RETURN,/* основной вернулся, ждём стабильность */
    AVR_STATE_SWITCHING,       /* пауза переключения: оба выключены */
    AVR_STATE_FAULT            /* авария: оба выключены, нужен ручной сброс */
} avr_state_t;

typedef struct {
    uint32_t main_voltage_mv;
    uint32_t main_freq_mhz;
    bool reserve_ready;        /* резерв запущен и готов принять нагрузку */
    bool main_contactor_closed;    /* обратная связь контакторов */
    bool reserve_contactor_closed;
    bool manual_stop;
} avr_inputs_t;

static const avr_config_t *cfg;
static avr_inputs_t inputs;
static avr_state_t state = AVR_STATE_INIT;
static avr_state_t state_after_switch = AVR_STATE_INIT;
static uint32_t state_since_ms;
static uint32_t main_bad_since_ms;
static uint32_t main_good_since_ms;
static uint32_t reserve_ready_since_ms;
static bool main_bad_timing;
static bool main_good_timing;
static bool reserve_ready_timing;

/* Реализуется в проекте: АЦП/захват частоты/входы обратной связи.
 * Должна быть короткой и неблокирующей. */
extern void board_read_inputs(avr_inputs_t *out);

static bool elapsed(uint32_t now, uint32_t since, uint32_t period_ms)
{
    /* Вычитание uint32_t корректно переживает переполнение HAL_GetTick(),
     * пока период меньше диапазона типа. */
    return (uint32_t)(now - since) >= period_ms;
}

static bool config_valid(void)
{
    return cfg != NULL && cfg->main_voltage_min_mv > 0U &&
           cfg->main_freq_min_mhz > 0U && cfg->switch_dead_time_ms > 0U &&
           cfg->feedback_timeout_ms > 0U;
}

static void contactors_off(void)
{
    /* Сначала выключить оба, только потом включать нужный:
     * программная взаимная блокировка. Аппаратная обязательна отдельно. */
    HAL_GPIO_WritePin(AVR_MAIN_CONTACTOR_PORT, AVR_MAIN_CONTACTOR_PIN, GPIO_PIN_RESET);
    HAL_GPIO_WritePin(AVR_RESERVE_CONTACTOR_PORT, AVR_RESERVE_CONTACTOR_PIN, GPIO_PIN_RESET);
}

static void enter_state(avr_state_t next, uint32_t now)
{
    state = next;
    state_since_ms = now;
}

static void enter_fault(uint32_t now)
{
    contactors_off();
    enter_state(AVR_STATE_FAULT, now);
}

static void start_switch(avr_state_t target, uint32_t now)
{
    contactors_off();                 /* никогда не включаем второй поверх первого */
    state_after_switch = target;
    enter_state(AVR_STATE_SWITCHING, now);
}

static bool main_is_bad(void)
{
    return inputs.main_voltage_mv < cfg->main_voltage_min_mv ||
           inputs.main_freq_mhz < cfg->main_freq_min_mhz;
}

static bool main_is_good(void)
{
    /* Гистерезис: возврат только выше порога плюс запас,
     * иначе на границе будет дребезг переключений. */
    return inputs.main_voltage_mv >= cfg->main_voltage_min_mv + cfg->main_voltage_hyst_mv &&
           inputs.main_freq_mhz >= cfg->main_freq_min_mhz + cfg->main_freq_hyst_mhz;
}

/* Задача 1: опрос входов. */
static void task_sample(uint32_t now)
{
    static uint32_t last;
    if (!elapsed(now, last, AVR_SAMPLE_PERIOD_MS)) {
        return;
    }
    last = now; /* для опроса допустим дрейф на время выполнения */
    board_read_inputs(&inputs);
    inputs.manual_stop =
        HAL_GPIO_ReadPin(AVR_MANUAL_STOP_PORT, AVR_MANUAL_STOP_PIN) == GPIO_PIN_RESET;
}

/* Задача 2: конечный автомат АВР. */
static void task_state(uint32_t now)
{
    static uint32_t last;
    if (!elapsed(now, last, AVR_STATE_PERIOD_MS)) {
        return;
    }
    last = now;

    if (!config_valid() || inputs.manual_stop) {
        if (state != AVR_STATE_FAULT) {
            enter_fault(now);
        }
        return;
    }
    /* Оба контактора замкнуты одновременно - авария, а не рабочий режим. */
    if (inputs.main_contactor_closed && inputs.reserve_contactor_closed) {
        enter_fault(now);
        return;
    }

    if (main_is_bad()) {
        if (!main_bad_timing) {
            main_bad_timing = true;
            main_bad_since_ms = now;
        }
        main_good_timing = false;
    } else if (main_is_good()) {
        if (!main_good_timing) {
            main_good_timing = true;
            main_good_since_ms = now;
        }
        main_bad_timing = false;
    }
    if (inputs.reserve_ready) {
        if (!reserve_ready_timing) {
            reserve_ready_timing = true;
            reserve_ready_since_ms = now;
        }
    } else {
        reserve_ready_timing = false;
    }

    switch (state) {
    case AVR_STATE_INIT:
        contactors_off();
        if (main_good_timing && elapsed(now, main_good_since_ms, cfg->return_delay_ms)) {
            start_switch(AVR_STATE_ON_MAIN, now);
        } else if (main_bad_timing && elapsed(now, main_bad_since_ms, cfg->loss_confirm_ms)) {
            enter_state(AVR_STATE_WAIT_RESERVE, now);
        }
        break;

    case AVR_STATE_ON_MAIN:
        if (!inputs.main_contactor_closed &&
            elapsed(now, state_since_ms, cfg->feedback_timeout_ms)) {
            enter_fault(now); /* команда была, подтверждения нет */
        } else if (main_bad_timing &&
                   elapsed(now, main_bad_since_ms, cfg->loss_confirm_ms)) {
            contactors_off();
            enter_state(AVR_STATE_WAIT_RESERVE, now);
        }
        break;

    case AVR_STATE_WAIT_RESERVE:
        contactors_off();
        if (reserve_ready_timing &&
            elapsed(now, reserve_ready_since_ms, cfg->reserve_ready_delay_ms)) {
            start_switch(AVR_STATE_ON_RESERVE, now);
        } else if (main_good_timing &&
                   elapsed(now, main_good_since_ms, cfg->return_delay_ms)) {
            start_switch(AVR_STATE_ON_MAIN, now);
        }
        break;

    case AVR_STATE_ON_RESERVE:
        if (!inputs.reserve_contactor_closed &&
            elapsed(now, state_since_ms, cfg->feedback_timeout_ms)) {
            enter_fault(now);
        } else if (main_good_timing &&
                   elapsed(now, main_good_since_ms, cfg->return_delay_ms)) {
            enter_state(AVR_STATE_WAIT_MAIN_RETURN, now);
        }
        break;

    case AVR_STATE_WAIT_MAIN_RETURN:
        if (main_bad_timing) {
            enter_state(AVR_STATE_ON_RESERVE, now); /* основной снова пропал */
        } else if (elapsed(now, state_since_ms, cfg->return_delay_ms)) {
            start_switch(AVR_STATE_ON_MAIN, now);
        }
        break;

    case AVR_STATE_SWITCHING:
        contactors_off(); /* пауза: дуга погасла, механика отпустила */
        if (elapsed(now, state_since_ms, cfg->switch_dead_time_ms)) {
            if (state_after_switch == AVR_STATE_ON_MAIN) {
                HAL_GPIO_WritePin(AVR_MAIN_CONTACTOR_PORT, AVR_MAIN_CONTACTOR_PIN,
                                  GPIO_PIN_SET);
            } else if (state_after_switch == AVR_STATE_ON_RESERVE) {
                HAL_GPIO_WritePin(AVR_RESERVE_CONTACTOR_PORT, AVR_RESERVE_CONTACTOR_PIN,
                                  GPIO_PIN_SET);
            }
            enter_state(state_after_switch, now);
        }
        break;

    case AVR_STATE_FAULT:
    default:
        contactors_off(); /* выход из аварии только ручным сбросом в проекте */
        break;
    }
}

/* Задача 3: индикация. Медленная, никому не мешает. */
static void task_indication(uint32_t now)
{
    static uint32_t last;
    if (!elapsed(now, last, AVR_INDICATION_PERIOD_MS)) {
        return;
    }
    last = now;
    HAL_GPIO_WritePin(AVR_LED_MAIN_PORT, AVR_LED_MAIN_PIN,
                      state == AVR_STATE_ON_MAIN ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(AVR_LED_RESERVE_PORT, AVR_LED_RESERVE_PIN,
                      state == AVR_STATE_ON_RESERVE ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(AVR_LED_FAULT_PORT, AVR_LED_FAULT_PIN,
                      state == AVR_STATE_FAULT ? GPIO_PIN_SET : GPIO_PIN_RESET);
}

void avr_init(const avr_config_t *config)
{
    cfg = config;
    contactors_off(); /* безопасное состояние до любых решений */
    state = AVR_STATE_INIT;
    state_since_ms = HAL_GetTick();
}

/* Вызывать из главного цикла. Никаких блокирующих задержек внутри:
 * каждая задача сама решает по тику, пора ей работать или нет. */
void avr_poll(void)
{
    uint32_t now = HAL_GetTick();
    task_sample(now);
    task_state(now);
    task_indication(now);
}
