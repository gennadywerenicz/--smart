#ifndef TZ4_APP_H
#define TZ4_APP_H
#include <stdbool.h>
#include <stdint.h>
#include "../thermo_logic.h" /* датчики ТЗ-3 и рампа вентилятора ТЗ-2 */
#include "pid.h"

/* App-слой ТЗ-4: связывает sensors (tz3_step), pid и fan (tz2_ramp_step).
   Режим управления и диагностика — разные поля: forced не прячет FAULT,
   degraded и disagreement, а защита по максимуму не отменяется forced. */

typedef enum {
    APP_MODE_AUTO = 0,
    APP_MODE_FORCED,
    APP_MODE_PROTECTIVE
} app_mode_t;

typedef struct {
    pid_cfg_t pid;
    tz2_cfg_t fan;
    int16_t hard_max_x10;        /* PV не ниже: защитные 100% */
    uint16_t forced_permille;    /* цель ручного теста */
    uint32_t forced_duration_ms; /* forced сам заканчивается по времени */
    uint32_t debounce_ms;
    bool button_active_high;
} app_cfg_t;

typedef struct {
    pid_t pid;
    tz2_t fan;
    bool forced_active;
    uint32_t forced_until_ms;
    bool button_stable_pressed;
    bool button_candidate_pressed;
    uint32_t button_candidate_since_ms;
    bool button_seen;
} app_t;

typedef struct {
    app_mode_t mode;
    uint16_t target_permille; /* цель до рампы вентилятора */
    uint16_t duty_permille;   /* фактический выход после рампы */
    bool fault;               /* хотя бы один датчик в FAULT */
    bool fault_both;
    bool degraded;
    bool disagreement;
    bool protective;          /* защита активна в этом цикле */
    bool forced_active;       /* ручной тест активен, даже если защита выше */
    bool pid_dt_error;
} app_out_t;

void app_init(app_t *s);
/* Кнопка: ISR только кладёт событие/уровень с меткой времени в очередь.
   Сюда главный цикл передаёт текущий уровень; debounce и переключение
   forced выполняются здесь, вне ISR. Возвращает true на принятое нажатие. */
bool app_button_poll(app_t *s, const app_cfg_t *cfg, bool raw_high,
                     uint32_t now_ms);
/* Один цикл приложения. sensors — результат tz3_step этого же цикла. */
bool app_step(app_t *s, const app_cfg_t *cfg, const tz3_out_t *sensors,
              uint32_t now_ms, uint32_t dt_ms, app_out_t *out);
#endif
