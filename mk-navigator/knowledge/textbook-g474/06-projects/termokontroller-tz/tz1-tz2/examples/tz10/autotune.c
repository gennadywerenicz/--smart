#include "autotune.h"
#include <math.h>
#include <string.h>

bool autotune_start(autotune_t *s, const autotune_cfg_t *cfg, uint32_t now_ms)
{
    if (s == NULL || cfg == NULL) return false;
    if (cfg->hysteresis_x10 <= 0) return false;
    if (cfg->output_high > 1000 || cfg->output_low > 1000 ||
        cfg->output_high <= cfg->output_low)
        return false;
    if (cfg->temp_min_x10 >= cfg->setpoint_x10 ||
        cfg->temp_max_x10 <= cfg->setpoint_x10)
        return false;
    if (cfg->max_duration_ms == 0 || cfg->required_cycles == 0) return false;
    memset(s, 0, sizeof(*s));
    s->cfg = *cfg;
    s->state = AUTOTUNE_RUNNING;
    s->start_ms = now_ms;
    s->last_switch_ms = now_ms;
    s->output_high_now = true;
    s->output_permille = cfg->output_high;
    s->cycle_peak_x10 = -32768;
    s->cycle_trough_x10 = 32767;
    return true;
}

static uint16_t abort_with(autotune_t *s, autotune_state_t st)
{
    s->state = st;
    /* Безопасный выход задаёт приложение по процессу; здесь реле уходит
       на нижний уровень опыта, а не остаётся на нагреве. */
    s->output_permille = s->cfg.output_low;
    return s->output_permille;
}

uint16_t autotune_step(autotune_t *s, int16_t pv_x10, uint32_t now_ms)
{
    if (s == NULL) return 0;
    if (s->state != AUTOTUNE_RUNNING) return s->output_permille;
    if (pv_x10 < s->cfg.temp_min_x10 || pv_x10 > s->cfg.temp_max_x10)
        return abort_with(s, AUTOTUNE_ABORTED_LIMIT);
    if ((uint32_t)(now_ms - s->start_ms) > s->cfg.max_duration_ms)
        return abort_with(s, AUTOTUNE_ABORTED_TIMEOUT);

    if (pv_x10 > s->cycle_peak_x10) s->cycle_peak_x10 = pv_x10;
    if (pv_x10 < s->cycle_trough_x10) s->cycle_trough_x10 = pv_x10;

    bool want_high = s->output_high_now;
    if (s->output_high_now &&
        pv_x10 >= s->cfg.setpoint_x10 + s->cfg.hysteresis_x10)
        want_high = false;
    if (!s->output_high_now &&
        pv_x10 <= s->cfg.setpoint_x10 - s->cfg.hysteresis_x10)
        want_high = true;
    if (want_high == s->output_high_now) return s->output_permille;

    /* Переключение вниз после пика / вверх после впадины. Полный период
       меряем между одинаковыми фронтами (вверх->вверх). */
    if (want_high) {
        uint32_t period = (uint32_t)(now_ms - s->last_switch_ms);
        if (s->cycles > 0 || s->have_peak) {
            /* last_switch_ms здесь — прошлое переключение вверх только
               после первого полного цикла; до этого период не считаем. */
        }
        if (s->have_peak && s->have_trough) {
            if (period == 0) return abort_with(s, AUTOTUNE_ABORTED_UNSTABLE);
            s->period_sum_ms += period;
            if (s->period_min_ms == 0 || period < s->period_min_ms)
                s->period_min_ms = period;
            if (period > s->period_max_ms) s->period_max_ms = period;
            s->cycles++;
        }
        s->peak_x10 = s->cycle_peak_x10;
        s->have_peak = true;
        s->cycle_peak_x10 = pv_x10;
        s->cycle_trough_x10 = pv_x10;
        s->last_switch_ms = now_ms;
    } else {
        s->trough_x10 = s->cycle_trough_x10;
        s->have_trough = true;
    }
    s->output_high_now = want_high;
    s->output_permille = want_high ? s->cfg.output_high : s->cfg.output_low;

    if (s->cycles >= s->cfg.required_cycles) {
        float amp_x10 = ((float)s->peak_x10 - (float)s->trough_x10) / 2.0f;
        float d = ((float)s->cfg.output_high - (float)s->cfg.output_low) / 2.0f;
        if (amp_x10 <= (float)s->cfg.hysteresis_x10)
            return abort_with(s, AUTOTUNE_ABORTED_UNSTABLE);
        if (s->period_max_ms > s->period_min_ms * 3U / 2U)
            return abort_with(s, AUTOTUNE_ABORTED_UNSTABLE);
        s->amplitude_deg = amp_x10 / 10.0f;
        s->tu_s = (float)s->period_sum_ms / (float)s->cycles / 1000.0f;
        /* Описывающая функция реле: Ku = 4d/(pi*a). */
        s->ku_permille_per_deg = 4.0f * d / (3.14159265f * s->amplitude_deg);
        s->state = AUTOTUNE_DONE;
        s->output_permille = s->cfg.output_low;
    }
    return s->output_permille;
}

void autotune_cancel(autotune_t *s)
{
    if (s == NULL || s->state != AUTOTUNE_RUNNING) return;
    (void)abort_with(s, AUTOTUNE_CANCELLED);
}

bool autotune_suggest_pid(const autotune_t *s, bool conservative,
                          pid_gains_t *out)
{
    float kp, ti, td;
    if (s == NULL || out == NULL || s->state != AUTOTUNE_DONE) return false;
    if (s->ku_permille_per_deg <= 0.0f || s->tu_s <= 0.0f) return false;
    if (conservative) { /* Tyreus-Luyben */
        kp = s->ku_permille_per_deg / 3.2f;
        ti = 2.2f * s->tu_s;
        td = s->tu_s / 6.3f;
    } else {            /* Ziegler-Nichols, агрессивный */
        kp = 0.6f * s->ku_permille_per_deg;
        ti = 0.5f * s->tu_s;
        td = 0.125f * s->tu_s;
    }
    out->kp = kp;
    out->ki = kp / ti;
    out->kd = kp * td;
    return isfinite(out->kp) && isfinite(out->ki) && isfinite(out->kd);
}

bool fopdt_estimate(const fopdt_sample_t *samples, size_t count,
                    uint32_t step_time_ms, int32_t du_permille,
                    int16_t baseline_x10, int16_t final_x10,
                    fopdt_t *out)
{
    float dy_x10;
    float t_dead = -1.0f, t_63 = -1.0f;
    if (samples == NULL || out == NULL || count < 3 || du_permille == 0)
        return false;
    dy_x10 = (float)final_x10 - (float)baseline_x10;
    if (dy_x10 == 0.0f) return false;
    for (size_t i = 0; i < count; i++) {
        float frac;
        if (samples[i].t_ms < step_time_ms) continue;
        frac = ((float)samples[i].pv_x10 - (float)baseline_x10) / dy_x10;
        if (t_dead < 0.0f && frac >= 0.02f)
            t_dead = (float)(samples[i].t_ms - step_time_ms) / 1000.0f;
        if (t_63 < 0.0f && frac >= 0.632f)
            t_63 = (float)(samples[i].t_ms - step_time_ms) / 1000.0f;
    }
    if (t_dead < 0.0f || t_63 < 0.0f || t_63 <= t_dead) return false;
    out->gain_deg_per_permille = (dy_x10 / 10.0f) / (float)du_permille;
    out->dead_time_s = t_dead;
    out->tau_s = t_63 - t_dead;
    /* Финал по последнему замеру: не дошёл до 95% — оценка неопределённа. */
    {
        float last_frac = ((float)samples[count - 1].pv_x10 -
                           (float)baseline_x10) / dy_x10;
        out->uncertain = last_frac < 0.95f || last_frac > 1.05f;
    }
    return true;
}
