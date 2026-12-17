#include "split_range.h"
#include <stddef.h>

void split_init(split_t *s)
{
    if (s) *s = (split_t){0};
}

static bool cfg_ok(const split_cfg_t *c)
{
    return c && c->deadband_enter_permille < c->deadband_exit_permille &&
           c->deadband_exit_permille < 1000 &&
           c->heater_min_permille <= c->heater_max_permille &&
           c->heater_max_permille <= 1000 &&
           c->fan_min_permille <= c->fan_max_permille &&
           c->fan_max_permille <= 1000 && c->fault_fan_permille <= 1000 &&
           (!c->valve_enabled ||
            c->valve_off_fan_permille < c->valve_on_fan_permille);
}

/* Линейный slew-rate в тысячных промилле: шаг = rate * dt_ms,
   остаток не теряется, цель не перелетается. */
static uint32_t slew(uint32_t current_milli, uint16_t target_permille,
                     uint16_t rate_up, uint16_t rate_down, uint32_t dt_ms)
{
    uint32_t target_milli = (uint32_t)target_permille * 1000U;
    if (current_milli == target_milli) return current_milli;
    uint64_t step = (uint64_t)(target_milli > current_milli ? rate_up
                                                             : rate_down) *
                    dt_ms;
    if (target_milli > current_milli) {
        uint64_t next = (uint64_t)current_milli + step;
        return (uint32_t)(next > target_milli ? target_milli : next);
    }
    return step >= (uint64_t)(current_milli - target_milli)
               ? target_milli
               : current_milli - (uint32_t)step;
}

/* Модуль сигнала от порога выхода из deadband до 1000 отображается
   в диапазон min..max выхода: у порога минимум, на полном сигнале максимум. */
static uint16_t map_side(uint16_t magnitude, const split_cfg_t *cfg,
                         uint16_t min_out, uint16_t max_out)
{
    uint32_t span_in = 1000U - cfg->deadband_exit_permille;
    uint32_t demand = ((uint32_t)(magnitude - cfg->deadband_exit_permille) *
                           1000U +
                       span_in / 2) /
                      span_in; /* 0..1000 */
    return (uint16_t)(min_out +
                      (demand * (uint32_t)(max_out - min_out) + 500U) / 1000U);
}

bool split_step(split_t *s, const split_cfg_t *cfg,
                int16_t control_permille, bool fault, uint32_t dt_ms,
                split_out_t *out)
{
    if (!out) return false;
    *out = (split_out_t){0};
    if (!s || !cfg_ok(cfg)) {
        out->state = SPLIT_FAULT;
        out->fault = true;
        out->fan_permille = 1000; /* битый конфиг не выключает охлаждение */
        return false;
    }
    int32_t u = control_permille;
    if (u > 1000) u = 1000;
    if (u < -1000) u = -1000;
    uint16_t magnitude = (uint16_t)(u < 0 ? -u : u);

    uint16_t heater_target = 0;
    uint16_t fan_target = 0;

    if (fault) {
        /* Нагреватель при FAULT выключается сразу, без рампы вниз:
           неизвестная температура не должна продолжать греться.
           Вентилятор идёт к безопасной цели аварийной скоростью или сразу. */
        s->state = SPLIT_FAULT;
        s->pending_state = SPLIT_IDLE;
        s->dwell_remaining_ms = 0;
        s->heater_milli_permille = 0;
        if (cfg->fault_fan_ramp_permille_per_s == 0)
            s->fan_milli_permille = (uint32_t)cfg->fault_fan_permille * 1000U;
        else
            s->fan_milli_permille = slew(s->fan_milli_permille,
                                         cfg->fault_fan_permille,
                                         cfg->fault_fan_ramp_permille_per_s,
                                         cfg->fault_fan_ramp_permille_per_s,
                                         dt_ms);
        s->valve_open = cfg->valve_enabled && cfg->valve_fault_open;
    } else {
        if (s->state == SPLIT_FAULT) s->state = SPLIT_IDLE;

        split_state_t wanted = SPLIT_IDLE;
        if (s->state == SPLIT_HEATING || s->state == SPLIT_COOLING) {
            /* Активная сторона держится, пока сигнал не войдёт в deadband
               или не перейдёт через него на другую сторону. */
            if (magnitude > cfg->deadband_enter_permille)
                wanted = u < 0 ? SPLIT_HEATING : SPLIT_COOLING;
        } else if (magnitude >= cfg->deadband_exit_permille) {
            wanted = u < 0 ? SPLIT_HEATING : SPLIT_COOLING;
        }

        if (s->state == SPLIT_SWITCHING) {
            if (wanted == SPLIT_IDLE) {
                s->state = SPLIT_IDLE;
                s->pending_state = SPLIT_IDLE;
                s->dwell_remaining_ms = 0;
            } else {
                s->pending_state = wanted;
                if (dt_ms >= s->dwell_remaining_ms) {
                    s->state = wanted;
                    s->pending_state = SPLIT_IDLE;
                    s->dwell_remaining_ms = 0;
                } else {
                    s->dwell_remaining_ms -= dt_ms;
                }
            }
        } else if ((s->state == SPLIT_HEATING && wanted == SPLIT_COOLING) ||
                   (s->state == SPLIT_COOLING && wanted == SPLIT_HEATING)) {
            /* Взаимная блокировка: смена стороны только через выдержку
               с обоими выходами в нуле. Программная блокировка не заменяет
               аппаратную, если одновременное включение опасно. */
            s->state = SPLIT_SWITCHING;
            s->pending_state = wanted;
            s->dwell_remaining_ms = cfg->interlock_dwell_ms;
            s->heater_milli_permille = 0;
            s->fan_milli_permille = 0;
            if (cfg->interlock_dwell_ms == 0) {
                s->state = wanted;
                s->pending_state = SPLIT_IDLE;
            }
        } else {
            s->state = wanted;
        }

        if (s->state == SPLIT_HEATING)
            heater_target = map_side(magnitude, cfg, cfg->heater_min_permille,
                                     cfg->heater_max_permille);
        else if (s->state == SPLIT_COOLING)
            fan_target = map_side(magnitude, cfg, cfg->fan_min_permille,
                                  cfg->fan_max_permille);

        if (s->state == SPLIT_SWITCHING) {
            s->heater_milli_permille = 0;
            s->fan_milli_permille = 0;
        } else {
            s->heater_milli_permille =
                slew(s->heater_milli_permille, heater_target,
                     cfg->heater_ramp_up_permille_per_s,
                     cfg->heater_ramp_down_permille_per_s, dt_ms);
            s->fan_milli_permille =
                slew(s->fan_milli_permille, fan_target,
                     cfg->fan_ramp_up_permille_per_s,
                     cfg->fan_ramp_down_permille_per_s, dt_ms);
        }

        /* Клапан, если он есть в объекте: гистерезис по цели вентилятора,
           чтобы не щёлкать на пороге. Нет клапана — выход всегда закрыт. */
        if (!cfg->valve_enabled)
            s->valve_open = false;
        else if (!s->valve_open && fan_target >= cfg->valve_on_fan_permille)
            s->valve_open = true;
        else if (s->valve_open && fan_target <= cfg->valve_off_fan_permille)
            s->valve_open = false;
    }

    out->state = s->state;
    out->heater_permille =
        (uint16_t)((s->heater_milli_permille + 500U) / 1000U);
    out->fan_permille = (uint16_t)((s->fan_milli_permille + 500U) / 1000U);
    out->valve_open = s->valve_open;
    out->fault = fault;
    out->interlocked = s->state == SPLIT_SWITCHING;
    return true;
}
