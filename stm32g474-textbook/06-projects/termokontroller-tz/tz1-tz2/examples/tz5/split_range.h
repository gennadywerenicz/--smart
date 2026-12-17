#ifndef TZ5_SPLIT_RANGE_H
#define TZ5_SPLIT_RANGE_H
#include <stdbool.h>
#include <stdint.h>

/* ТЗ-5: один знаковый управляющий сигнал split-range.
   u < 0: нагрев, u > 0: охлаждение вентилятором, около нуля: deadband.
   Выходы — промилле 0..1000. Нагреватель и вентилятор одновременно не
   включаются: смена стороны проходит через выдержку с обоими выходами 0.
   FAULT: нагреватель сразу 0, вентилятор — по заданной безопасной цели,
   клапан — в заданное аварийное положение. */

typedef enum {
    SPLIT_IDLE = 0,
    SPLIT_HEATING,
    SPLIT_COOLING,
    SPLIT_SWITCHING, /* оба выхода 0, ждём interlock_dwell_ms */
    SPLIT_FAULT
} split_state_t;

typedef struct {
    uint16_t deadband_enter_permille; /* |u| не выше: уйти в idle */
    uint16_t deadband_exit_permille;  /* из idle старт только от этого |u| */
    uint16_t heater_min_permille;
    uint16_t heater_max_permille;
    uint16_t fan_min_permille;
    uint16_t fan_max_permille;
    uint16_t heater_ramp_up_permille_per_s;
    uint16_t heater_ramp_down_permille_per_s;
    uint16_t fan_ramp_up_permille_per_s;
    uint16_t fan_ramp_down_permille_per_s;
    uint32_t interlock_dwell_ms;
    bool valve_enabled;               /* false: клапана в объекте нет */
    uint16_t valve_on_fan_permille;   /* порог открытия по цели вентилятора */
    uint16_t valve_off_fan_permille;  /* порог закрытия, ниже порога открытия */
    bool valve_fault_open;            /* аварийное положение по процессу */
    uint16_t fault_fan_permille;      /* безопасная цель вентилятора при FAULT */
    uint16_t fault_fan_ramp_permille_per_s; /* 0 = сразу */
} split_cfg_t;

typedef struct {
    split_state_t state;
    split_state_t pending_state; /* HEATING или COOLING после выдержки */
    uint32_t dwell_remaining_ms;
    uint32_t heater_milli_permille;
    uint32_t fan_milli_permille;
    bool valve_open;
} split_t;

typedef struct {
    split_state_t state;
    uint16_t heater_permille;
    uint16_t fan_permille;
    bool valve_open;
    bool fault;
    bool interlocked; /* идёт выдержка смены стороны, оба выхода 0 */
} split_out_t;

void split_init(split_t *s);
/* control_permille: -1000..1000. fault=true перекрывает управляющий сигнал. */
bool split_step(split_t *s, const split_cfg_t *cfg,
                int16_t control_permille, bool fault, uint32_t dt_ms,
                split_out_t *out);
#endif
