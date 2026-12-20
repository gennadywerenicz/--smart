#include "thermo_logic.h"
#include <stddef.h>
#include <limits.h>

bool ema_i32_step(ema_i32_t *s, int32_t x, uint16_t k, int32_t *out)
{
    if (!s || !out || k == 0) return false;
    int64_t x_q8 = (int64_t)x * 256;
    if (!s->ready) {
        s->y_q8 = x_q8;
        s->ready = true;
    } else {
        int64_t diff = x_q8 - s->y_q8;
        int64_t half = k / 2;
        /* Округление шага к ближайшему, половина — от нуля. Дробная часть
           состояния сохраняется, поэтому шаг меньше единицы выхода не теряется. */
        s->y_q8 += diff >= 0 ? (diff + half) / k : -((-diff + half) / k);
    }
    int64_t y = s->y_q8 >= 0 ? (s->y_q8 + 128) / 256
                             : -((-s->y_q8 + 128) / 256);
    if (y < INT32_MIN || y > INT32_MAX) return false;
    *out = (int32_t)y;
    return true;
}

bool ema_q4_step(ema_q4_t *s, int32_t x, uint16_t k, int32_t *out)
{
    if (!s || !out || k == 0) return false;
    int64_t x_x16 = (int64_t)x * 16;
    if (x_x16 < INT32_MIN || x_x16 > INT32_MAX) return false;
    int64_t y_x16;
    if (!s->ready) {
        y_x16 = x_x16;
    } else {
        int64_t diff = x_x16 - s->y_x16;
        int64_t half = k / 2;
        /* Шаг делением с округлением к ближайшему, не >>: сдвиг отрицательной
           разницы округляет вниз и даёт асимметрию фильтра. */
        int64_t step = diff >= 0 ? (diff + half) / k : -((-diff + half) / k);
        y_x16 = (int64_t)s->y_x16 + step;
    }
    if (y_x16 < INT32_MIN || y_x16 > INT32_MAX) return false;
    s->y_x16 = (int32_t)y_x16;
    s->ready = true;
    *out = (int32_t)(y_x16 >= 0 ? (y_x16 + 8) / 16
                                : -((-y_x16 + 8) / 16));
    return true;
}

bool oversample_sum_shift_u16(const uint16_t *samples, uint32_t count,
                              uint8_t shift, uint32_t *out)
{
    if (!samples || !out || count == 0 || count > 256 ||
        (count & (count - 1)) != 0 || shift > 8)
        return false;
    uint32_t sum = 0;
    for (uint32_t i = 0; i < count; i++) sum += samples[i];
    uint32_t rounding = shift == 0 ? 0U : (1U << (shift - 1));
    *out = (sum + rounding) >> shift;
    return true;
}

bool interp_piecewise_i32(int32_t x, const interp_point_t *p, uint32_t n,
                          int32_t *out)
{
    if (!p || !out || n < 2 || x < p[0].x || x > p[n - 1].x) return false;
    for (uint32_t i = 0; i + 1 < n; i++) {
        int64_t dx = (int64_t)p[i + 1].x - p[i].x;
        if (dx <= 0) return false;
        if (x > p[i + 1].x) continue;
        int64_t dy = (int64_t)p[i + 1].y - p[i].y;
        int64_t num = ((int64_t)x - p[i].x) * dy;
        int64_t add = num >= 0 ? (num + dx / 2) / dx
                               : -((-num + dx / 2) / dx);
        int64_t y = (int64_t)p[i].y + add;
        if (y < INT32_MIN || y > INT32_MAX) return false;
        *out = (int32_t)y;
        return true;
    }
    return false;
}

bool ntc_temp_x10(uint16_t adc, const ntc_point_t *t, uint32_t n, int16_t *out)
{
    if (!t || !out || n < 2) return false;
    /* Таблица для схемы VDDA -> Rfix -> PA0 -> NTC -> GND:
       нагрев уменьшает Rntc и код ADC, adc строго убывает с температурой. */
    if (adc > t[0].adc || adc < t[n - 1].adc) return false;
    for (uint32_t i = 0; i + 1 < n; i++) {
        if (t[i].adc <= t[i + 1].adc) return false;
        if (adc <= t[i].adc && adc >= t[i + 1].adc) {
            int32_t da = (int32_t)t[i].adc - t[i + 1].adc;
            int32_t dt = (int32_t)t[i + 1].temp_x10 - t[i].temp_x10;
            int32_t x = (int32_t)t[i].adc - adc;
            *out = (int16_t)(t[i].temp_x10 + (x * dt + da / 2) / da);
            return true;
        }
    }
    return false;
}

void tz1_init(tz1_t *s) { *s = (tz1_t){0}; }

void tz1_manual_test(tz1_t *s, uint32_t now_ms, uint32_t duration_ms)
{
    if (!s || duration_ms == 0) return;
    s->manual_active = true;
    s->manual_until_ms = now_ms + duration_ms;
}

bool tz1_step(tz1_t *s, const tz1_cfg_t *cfg, bool valid, int16_t temp_x10,
              uint32_t now_ms)
{
    if (!s || !cfg) return true; /* нет конфигурации: безопасно для охлаждения */
    if (s->manual_active && (int32_t)(now_ms - s->manual_until_ms) >= 0)
        s->manual_active = false;

    if (!valid) {
        s->good_count = 0;
        if (s->bad_count < 255) s->bad_count++;
        if (s->bad_count >= (cfg->fault_bad_needed ? cfg->fault_bad_needed : 1))
            s->fault = true;
    } else {
        s->bad_count = 0;
        if (s->fault) {
            /* Хорошие замеры при FAULT только считаются. В фильтр они не идут:
               при восстановлении состояние переинициализируется текущим. */
            if (s->good_count < 255) s->good_count++;
            if (s->good_count >=
                (cfg->fault_good_needed ? cfg->fault_good_needed : 1)) {
                s->fault = false;
                s->good_count = 0;
                s->temp_filt_x100 = temp_x10 * 10; /* не тащить старую температуру */
                s->filter_ready = true;
            }
        } else if (!s->filter_ready) {
            s->temp_filt_x100 = temp_x10 * 10;
            s->filter_ready = true;
        } else {
            int32_t a = cfg->ema_alpha_q15 > 32768 ? 32768 : cfg->ema_alpha_q15;
            int64_t delta = (int64_t)(temp_x10 * 10 - s->temp_filt_x100) * a;
            s->temp_filt_x100 += (int32_t)((delta + (delta >= 0 ? 16384 : -16384)) / 32768);
        }
    }

    if (s->fault) s->fan_on = true;
    else if (s->manual_active) s->fan_on = true;
    else if (valid && s->filter_ready) {
        if (!s->fan_on && s->temp_filt_x100 >= cfg->on_x10 * 10) s->fan_on = true;
        else if (s->fan_on && s->temp_filt_x100 <= cfg->off_x10 * 10) s->fan_on = false;
    }
    return s->fan_on;
}

uint16_t tz2_target_permille(const tz2_cfg_t *cfg, int16_t temp_x10,
                             bool fault, bool manual)
{
    if (!cfg || fault || manual) return 1000;
    int32_t span = (int32_t)cfg->full_x10 - cfg->start_x10;
    if (span <= 0) return 1000; /* битый конфиг не должен выключать охлаждение */
    if (temp_x10 <= cfg->start_x10) return 0;
    if (temp_x10 >= cfg->full_x10) return 1000;
    int32_t duty = ((int32_t)(temp_x10 - cfg->start_x10) * 1000 + span / 2) / span;
    uint16_t min_duty = cfg->min_permille > 1000 ? 1000 : cfg->min_permille;
    if (duty > 0 && duty < min_duty) duty = min_duty;
    return (uint16_t)(duty > 1000 ? 1000 : duty);
}

static uint16_t tz2_publish_duty(tz2_t *s)
{
    s->duty_permille =
        (uint16_t)((s->duty_milli_permille + 500U) / 1000U);
    return s->duty_permille;
}

uint16_t tz2_ramp_step(tz2_t *s, const tz2_cfg_t *cfg, uint16_t target,
                       bool fault, uint32_t dt_ms)
{
    if (!s || !cfg) return 1000;
    if (s->duty_milli_permille > 1000000U) s->duty_milli_permille = 1000000U;
    if (target > 1000) target = 1000;

    if (fault) {
        /* Авария не ждёт обычную рампу и не зависит от отфильтрованной
           температуры. Ноль скорости здесь — явный выбор "сразу 100%";
           конечная скорость нужна, если питание/драйвер не держат пуск. */
        target = 1000;
        s->kick_remaining_ms = 0;
        if (cfg->fault_ramp_permille_per_s == 0) {
            s->duty_milli_permille = 1000000U;
            return tz2_publish_duty(s);
        }
    } else if (target == 0) {
        s->kick_remaining_ms = 0;
    } else if (s->kick_remaining_ms > 0) {
        s->kick_remaining_ms = dt_ms >= s->kick_remaining_ms
                                   ? 0
                                   : (uint16_t)(s->kick_remaining_ms - dt_ms);
        return tz2_publish_duty(s); /* выдержать стартовый импульс */
    } else if (s->duty_milli_permille == 0) {
        uint16_t start = cfg->start_permille ? cfg->start_permille
                                             : cfg->min_permille;
        if (start > 1000) start = 1000;
        if (start > target && cfg->start_kick_ms > 0) {
            s->duty_milli_permille = (uint32_t)start * 1000U;
            s->kick_remaining_ms = cfg->start_kick_ms;
            return tz2_publish_duty(s);
        }
        if (start > 0 && start <= target)
            s->duty_milli_permille = (uint32_t)start * 1000U;
    }

    uint32_t target_milli = (uint32_t)target * 1000U;
    if (s->duty_milli_permille == target_milli || dt_ms == 0)
        return tz2_publish_duty(s);

    uint32_t rate = fault ? cfg->fault_ramp_permille_per_s
                    : target_milli > s->duty_milli_permille
                          ? cfg->ramp_up_permille_per_s
                          : cfg->ramp_down_permille_per_s;
    /* Скорость в промилле/с, состояние в тысячных промилле:
       приращение = rate * dt_ms. Остаток не теряется, медленная рампа не
       превращается в минимум 1 промилле на каждый вызов. */
    uint64_t step_milli = (uint64_t)rate * dt_ms;
    if (target_milli > s->duty_milli_permille) {
        uint64_t next = (uint64_t)s->duty_milli_permille + step_milli;
        s->duty_milli_permille =
            (uint32_t)(next > target_milli ? target_milli : next);
    } else {
        s->duty_milli_permille =
            step_milli >= (uint64_t)(s->duty_milli_permille - target_milli)
                ? target_milli
                : s->duty_milli_permille - (uint32_t)step_milli;
    }
    return tz2_publish_duty(s);
}

uint32_t tz2_ccr_from_permille(uint32_t arr, uint16_t duty_permille)
{
    if (duty_permille > 1000) duty_permille = 1000;
    uint64_t period_ticks = (uint64_t)arr + 1U;
    return (uint32_t)((period_ticks * duty_permille + 500U) / 1000U);
}

void tz3_init(tz3_t *s)
{
    if (s) *s = (tz3_t){0};
}

static int32_t tz3_round_div_i64(int64_t num, int64_t den)
{
    return (int32_t)(num >= 0 ? (num + den / 2) / den
                              : -((-num + den / 2) / den));
}

static bool tz3_sensor_update(tz3_sensor_t *s, const tz3_cfg_t *cfg,
                              int idx, uint16_t adc)
{
    int16_t raw_temp_x10;
    bool valid = ntc_temp_x10(adc, cfg->table[idx], cfg->table_count[idx],
                              &raw_temp_x10);
    int32_t temp_x10 = valid ? (int32_t)raw_temp_x10 + cfg->offset_x10[idx] : 0;

    /* Скачок быстрее тепловой инерции точки — плохой замер, а не новая
       температура. При уже зафиксированном FAULT проверку не применяем:
       иначе датчик после ремонта навсегда сравнивался бы со старым значением
       и не мог восстановиться. */
    if (valid && !s->fault && s->filter_ready && cfg->max_jump_x10 > 0) {
        int32_t jump = temp_x10 - s->last_temp_x10;
        if (jump < 0) jump = -jump;
        if (jump > cfg->max_jump_x10) valid = false;
    }

    if (!valid) {
        s->good_count = 0;
        if (s->bad_count < 255) s->bad_count++;
        if (s->bad_count >= (cfg->fault_bad_needed ? cfg->fault_bad_needed : 1))
            s->fault = true;
        return false; /* в этом цикле датчик не usable, EMA не двигаем */
    }

    s->bad_count = 0;
    if (s->fault) {
        if (s->good_count < 255) s->good_count++;
        if (s->good_count < (cfg->fault_good_needed ? cfg->fault_good_needed : 1))
            return false; /* хорошие замеры при FAULT только считаются */
        s->fault = false;
        s->good_count = 0;
        s->temp_filt_x100 = temp_x10 * 10; /* переинициализация, не старая EMA */
        s->filter_ready = true;
    } else if (!s->filter_ready) {
        s->temp_filt_x100 = temp_x10 * 10;
        s->filter_ready = true;
    } else {
        int32_t a = cfg->ema_alpha_q15 > 32768 ? 32768 : cfg->ema_alpha_q15;
        int64_t delta = (int64_t)(temp_x10 * 10 - s->temp_filt_x100) * a;
        s->temp_filt_x100 += tz3_round_div_i64(delta, 32768);
    }
    s->last_temp_x10 = temp_x10;
    return true;
}

bool tz3_step(tz3_t *s, const tz3_cfg_t *cfg, const uint16_t adc[2],
              tz3_out_t *out)
{
    if (!out) return false;
    *out = (tz3_out_t){0};
    if (!s || !cfg || !adc || !cfg->table[0] || !cfg->table[1] ||
        cfg->table_count[0] < 2 || cfg->table_count[1] < 2 ||
        cfg->disagreement_warn_x10 < 0 ||
        cfg->disagreement_clear_x10 < 0 ||
        cfg->disagreement_clear_x10 > cfg->disagreement_warn_x10) {
        out->protective_100 = true;
        out->config_error = true;
        return false;
    }

    for (int i = 0; i < 2; i++) {
        out->sensor_usable[i] = tz3_sensor_update(&s->sensor[i], cfg, i, adc[i]);
        out->sensor_fault[i] = s->sensor[i].fault;
        out->sensor_temp_x10[i] =
            tz3_round_div_i64(s->sensor[i].temp_filt_x100, 10);
    }
    out->fault_both = out->sensor_fault[0] && out->sensor_fault[1];

    if (!out->sensor_usable[0] && !out->sensor_usable[1]) {
        /* Нет ни одного достоверного замера в этом цикле. Не держим последнюю
           скважность и не усредняем мусор: охлаждение на 100%. */
        s->disagreement = false;
        s->disagreement_bad_count = 0;
        s->disagreement_good_count = 0;
        out->protective_100 = true;
        return true;
    }

    if (out->sensor_usable[0] != out->sensor_usable[1]) {
        int i = out->sensor_usable[0] ? 0 : 1;
        s->disagreement = false;
        s->disagreement_bad_count = 0;
        s->disagreement_good_count = 0;
        out->degraded = true;
        out->control_valid = true;
        out->control_temp_x10 = out->sensor_temp_x10[i];
        return true;
    }

    int32_t diff = (int32_t)out->sensor_temp_x10[0] - out->sensor_temp_x10[1];
    if (diff < 0) diff = -diff;
    out->disagreement_now = diff > cfg->disagreement_warn_x10;
    if (out->disagreement_now) {
        s->disagreement_good_count = 0;
        if (s->disagreement_bad_count < 255) s->disagreement_bad_count++;
        if (s->disagreement_bad_count >=
            (cfg->disagreement_bad_needed ? cfg->disagreement_bad_needed : 1))
            s->disagreement = true;
    } else if (diff <= cfg->disagreement_clear_x10) {
        s->disagreement_bad_count = 0;
        if (s->disagreement) {
            if (s->disagreement_good_count < 255)
                s->disagreement_good_count++;
            if (s->disagreement_good_count >=
                (cfg->disagreement_good_needed ? cfg->disagreement_good_needed : 1)) {
                s->disagreement = false;
                s->disagreement_good_count = 0;
            }
        }
    } else {
        /* Между clear и warn состояние диагностики сохраняется: гистерезис. */
        s->disagreement_bad_count = 0;
        s->disagreement_good_count = 0;
    }
    out->disagreement = s->disagreement;
    out->control_valid = true;

    int16_t t0 = out->sensor_temp_x10[0];
    int16_t t1 = out->sensor_temp_x10[1];
    if (cfg->combine_mode == TZ3_COMBINE_MAX || out->disagreement_now ||
        out->disagreement) {
        out->control_temp_x10 = t0 > t1 ? t0 : t1;
    } else if (cfg->combine_mode == TZ3_COMBINE_AVERAGE) {
        out->control_temp_x10 =
            (int16_t)tz3_round_div_i64((int64_t)t0 + t1, 2);
    } else if (cfg->combine_mode == TZ3_COMBINE_WEIGHTED) {
        int64_t wsum = (int64_t)cfg->weight_permille[0] + cfg->weight_permille[1];
        if (wsum <= 0) {
            out->config_error = true;
            out->control_temp_x10 = t0 > t1 ? t0 : t1; /* безопасный fallback */
        } else {
            out->control_temp_x10 = (int16_t)tz3_round_div_i64(
                (int64_t)t0 * cfg->weight_permille[0] +
                    (int64_t)t1 * cfg->weight_permille[1],
                wsum);
        }
    } else {
        out->config_error = true;
        out->control_temp_x10 = t0 > t1 ? t0 : t1;
    }
    return true;
}
