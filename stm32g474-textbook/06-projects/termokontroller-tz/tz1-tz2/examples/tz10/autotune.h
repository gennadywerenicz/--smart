#ifndef TZ10_AUTOTUNE_H
#define TZ10_AUTOTUNE_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ТЗ-10: релейная автонастройка и оценка FOPDT, чистая логика без HAL.
   Температура — десятые градуса, выход — промилле 0..1000.
   Autotune намеренно качает объект: вызывающий слой обязан до старта
   проверить FAULT датчиков, ручной режим, лимиты процесса и дать человеку
   отмену. Эта логика сама останавливается по температуре, времени,
   числу циклов и нестабильности периода. */

typedef enum {
    AUTOTUNE_IDLE = 0,
    AUTOTUNE_RUNNING,
    AUTOTUNE_DONE,
    AUTOTUNE_ABORTED_LIMIT,
    AUTOTUNE_ABORTED_TIMEOUT,
    AUTOTUNE_ABORTED_UNSTABLE,
    AUTOTUNE_CANCELLED
} autotune_state_t;

typedef struct {
    int16_t setpoint_x10;
    int16_t hysteresis_x10;     /* > шума, иначе реле дребезжит */
    uint16_t output_high;       /* промилле */
    uint16_t output_low;
    int16_t temp_min_x10;       /* жёсткие границы опыта */
    int16_t temp_max_x10;
    uint32_t max_duration_ms;
    uint8_t required_cycles;    /* полных периодов, обычно 3..5 */
} autotune_cfg_t;

typedef struct {
    autotune_state_t state;
    autotune_cfg_t cfg;
    uint32_t start_ms;
    uint32_t last_switch_ms;
    uint32_t period_sum_ms;
    uint32_t period_min_ms;
    uint32_t period_max_ms;
    uint8_t cycles;
    bool output_high_now;
    bool have_peak;
    bool have_trough;
    int16_t peak_x10;
    int16_t trough_x10;
    int16_t cycle_peak_x10;
    int16_t cycle_trough_x10;
    uint16_t output_permille;
    float ku_permille_per_deg; /* предельное усиление */
    float tu_s;                /* предельный период */
    float amplitude_deg;
} autotune_t;

typedef struct {
    float kp; /* промилле/градус */
    float ki; /* промилле/(градус*секунда) */
    float kd; /* промилле/(градус/секунда) */
} pid_gains_t;

bool autotune_start(autotune_t *s, const autotune_cfg_t *cfg, uint32_t now_ms);
/* Один шаг по свежему достоверному PV. Возвращает выход реле.
   При FAULT датчика вызывающий слой вызывает autotune_cancel(). */
uint16_t autotune_step(autotune_t *s, int16_t pv_x10, uint32_t now_ms);
void autotune_cancel(autotune_t *s);

/* conservative=true: Tyreus-Luyben, мягче. false: Ziegler-Nichols,
   агрессивный, часто даёт большой перелёт на тепловых объектах.
   Результат всё равно валидируют лимитами проекта и пробным пуском. */
bool autotune_suggest_pid(const autotune_t *s, bool conservative,
                          pid_gains_t *out);

/* FOPDT по step-тесту: K=dy/du, чистая задержка L и постоянная T.
   samples: время мс и PV x10, step_time_ms — момент скачка выхода,
   du_permille — величина скачка, baseline/final — установившиеся PV.
   uncertain=true, если финал не достигнут или пороги шумят: оценка
   годится только как старт, не как паспорт объекта. */
typedef struct {
    uint32_t t_ms;
    int16_t pv_x10;
} fopdt_sample_t;

typedef struct {
    float gain_deg_per_permille;
    float dead_time_s;
    float tau_s;
    bool uncertain;
} fopdt_t;

bool fopdt_estimate(const fopdt_sample_t *samples, size_t count,
                    uint32_t step_time_ms, int32_t du_permille,
                    int16_t baseline_x10, int16_t final_x10,
                    fopdt_t *out);
#endif
