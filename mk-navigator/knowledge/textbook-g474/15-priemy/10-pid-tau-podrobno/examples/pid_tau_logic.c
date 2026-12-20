#include "pid_tau_logic.h"

#include <math.h>
#include <stddef.h>

static bool finitef_ok(float x) { return isfinite(x); }

static float clampf(float x, float lo, float hi) {
    if (x < lo) return lo;
    if (x > hi) return hi;
    return x;
}

static float signf(float x) {
    if (x > 0.0f) return 1.0f;
    if (x < 0.0f) return -1.0f;
    return 0.0f;
}

/* ---------- Формы PID ---------- */

bool pid_isa_to_parallel(const pid_isa_t *in, pid_parallel_t *out) {
    if (!in || !out || !finitef_ok(in->kp) || !finitef_ok(in->ti_s) ||
        !finitef_ok(in->td_s) || in->ti_s < 0.0f || in->td_s < 0.0f)
        return false;
    out->kp = in->kp;
    out->ki = (in->ti_s > 0.0f) ? in->kp / in->ti_s : 0.0f;
    out->kd = in->kp * in->td_s;
    return true;
}

bool pid_parallel_to_isa(const pid_parallel_t *in, pid_isa_t *out) {
    if (!in || !out || !finitef_ok(in->kp) || !finitef_ok(in->ki) ||
        !finitef_ok(in->kd) || in->kp == 0.0f)
        return false;
    /* Знаки Ki/Kd должны соответствовать знаку Kp, иначе Ti/Td отрицательны:
     * это уже не ISA-форма, а другая структура регулятора. */
    if ((in->ki != 0.0f && (in->ki > 0.0f) != (in->kp > 0.0f)) ||
        (in->kd != 0.0f && (in->kd > 0.0f) != (in->kp > 0.0f)))
        return false;
    out->kp = in->kp;
    out->ti_s = (in->ki != 0.0f) ? in->kp / in->ki : 0.0f;
    out->td_s = in->kd / in->kp;
    return true;
}

bool pid_series_to_parallel(const pid_series_t *in, pid_parallel_t *out) {
    if (!in || !out || !finitef_ok(in->kp) || !finitef_ok(in->ti_s) ||
        !finitef_ok(in->td_s) || in->ti_s <= 0.0f || in->td_s < 0.0f)
        return false;
    float ratio = in->td_s / in->ti_s;
    out->kp = in->kp * (1.0f + ratio);
    out->ki = in->kp / in->ti_s;
    out->kd = in->kp * in->td_s;
    return true;
}

bool pid_parallel_to_series(const pid_parallel_t *in, pid_series_t *out) {
    pid_isa_t isa;
    if (!out || !pid_parallel_to_isa(in, &isa) || isa.ti_s <= 0.0f)
        return false;
    float disc = isa.ti_s * (isa.ti_s - 4.0f * isa.td_s);
    if (disc < 0.0f) return false;
    float root = sqrtf(disc);
    float ti_series = 0.5f * (isa.ti_s + root);
    float td_series = 0.5f * (isa.ti_s - root);
    if (ti_series <= 0.0f) return false;
    out->ti_s = ti_series;
    out->td_s = td_series;
    out->kp = isa.kp / (1.0f + td_series / ti_series);
    return true;
}

/* ---------- Дискретный PID ---------- */

float pid_error_deadband(float error, float deadband) {
    if (!finitef_ok(error) || !finitef_ok(deadband) || deadband <= 0.0f)
        return error;
    if (fabsf(error) <= deadband) return 0.0f;
    return error - signf(error) * deadband;
}

static bool pid_cfg_valid(const pid_controller_cfg_t *cfg) {
    return cfg && finitef_ok(cfg->gains.kp) && finitef_ok(cfg->gains.ki) &&
           finitef_ok(cfg->gains.kd) && finitef_ok(cfg->out_min) &&
           finitef_ok(cfg->out_max) && cfg->out_min < cfg->out_max &&
           finitef_ok(cfg->bias) && finitef_ok(cfg->setpoint_weight_b) &&
           finitef_ok(cfg->derivative_weight_c) &&
           finitef_ok(cfg->derivative_filter_tau_s) &&
           cfg->derivative_filter_tau_s >= 0.0f &&
           finitef_ok(cfg->tracking_time_s) &&
           finitef_ok(cfg->integral_min) && finitef_ok(cfg->integral_max) &&
           cfg->integral_min <= cfg->integral_max &&
           finitef_ok(cfg->error_deadband) && cfg->error_deadband >= 0.0f;
}

bool pid_controller_init(pid_controller_t *s) {
    if (!s) return false;
    s->integral_out = 0.0f;
    s->derivative_out = 0.0f;
    s->prev_derivative_input = 0.0f;
    s->ready = false;
    s->saturated = false;
    s->last_unsaturated = 0.0f;
    s->last_output = 0.0f;
    return true;
}

bool pid_controller_bumpless(pid_controller_t *s,
                             const pid_controller_cfg_t *cfg,
                             float setpoint, float pv, float target_out) {
    if (!s || !pid_cfg_valid(cfg) || !finitef_ok(setpoint) ||
        !finitef_ok(pv) || !finitef_ok(target_out))
        return false;
    float p = cfg->gains.kp * (cfg->setpoint_weight_b * setpoint - pv);
    s->derivative_out = 0.0f;
    s->integral_out = clampf(target_out - cfg->bias - p,
                             cfg->integral_min, cfg->integral_max);
    s->prev_derivative_input = pv - cfg->derivative_weight_c * setpoint;
    s->ready = true;
    s->last_unsaturated = cfg->bias + p + s->integral_out;
    s->last_output = clampf(s->last_unsaturated, cfg->out_min, cfg->out_max);
    s->saturated = s->last_output != s->last_unsaturated;
    return true;
}

bool pid_controller_step(pid_controller_t *s,
                         const pid_controller_cfg_t *cfg,
                         float setpoint, float pv, float dt_s,
                         float *out) {
    if (!s || !out || !pid_cfg_valid(cfg) || !finitef_ok(setpoint) ||
        !finitef_ok(pv) || !finitef_ok(dt_s) || dt_s <= 0.0f)
        return false;

    float derivative_input = pv - cfg->derivative_weight_c * setpoint;
    if (!s->ready) {
        s->prev_derivative_input = derivative_input;
        s->derivative_out = 0.0f;
        s->ready = true;
    }

    float error = setpoint - pv;
    float error_db = pid_error_deadband(error, cfg->error_deadband);
    float p = cfg->gains.kp * (cfg->setpoint_weight_b * setpoint - pv);

    /* D: -Kd*s/(1+Tf*s) от (PV-c*SP), дискретизация Tustin.
     * При Tf=0 формула вырождается в обычную разность. */
    float dx = derivative_input - s->prev_derivative_input;
    float tf = cfg->derivative_filter_tau_s;
    float denom = dt_s + 2.0f * tf;
    float d = ((2.0f * tf - dt_s) / denom) * s->derivative_out -
              (2.0f * cfg->gains.kd / denom) * dx;
    s->derivative_out = d;
    s->prev_derivative_input = derivative_input;

    bool in_deadband = cfg->error_deadband > 0.0f &&
                       fabsf(error) <= cfg->error_deadband;
    float integral_trial = s->integral_out;
    if (!(in_deadband && cfg->freeze_integral_in_deadband))
        integral_trial += cfg->gains.ki * error_db * dt_s;
    integral_trial = clampf(integral_trial, cfg->integral_min,
                            cfg->integral_max);

    float unsaturated = cfg->bias + p + integral_trial + d;
    float saturated = clampf(unsaturated, cfg->out_min, cfg->out_max);

    if (cfg->anti_windup == PID_AW_CONDITIONAL) {
        float integral_delta = integral_trial - s->integral_out;
        bool pushing_high = unsaturated > cfg->out_max && integral_delta > 0.0f;
        bool pushing_low = unsaturated < cfg->out_min && integral_delta < 0.0f;
        /* Смотрим направление прироста I, а не знак ошибки: так условие
         * работает и при обратном действии регулятора. */
        if (pushing_high || pushing_low) {
            integral_trial = s->integral_out;
            unsaturated = cfg->bias + p + integral_trial + d;
            saturated = clampf(unsaturated, cfg->out_min, cfg->out_max);
        }
    } else if (cfg->anti_windup == PID_AW_BACK_CALCULATION &&
               saturated != unsaturated) {
        float tt = cfg->tracking_time_s;
        if (tt <= 0.0f) {
            /* Оценка Tt=sqrt(Ti*Td), если обе части есть; иначе dt. */
            if (cfg->gains.ki != 0.0f && cfg->gains.kd != 0.0f &&
                cfg->gains.kp != 0.0f) {
                float ti = fabsf(cfg->gains.kp / cfg->gains.ki);
                float td = fabsf(cfg->gains.kd / cfg->gains.kp);
                tt = sqrtf(ti * td);
            }
            if (tt <= 0.0f || !finitef_ok(tt)) tt = dt_s;
        }
        integral_trial += (saturated - unsaturated) * (dt_s / tt);
        integral_trial = clampf(integral_trial, cfg->integral_min,
                                cfg->integral_max);
        unsaturated = cfg->bias + p + integral_trial + d;
        saturated = clampf(unsaturated, cfg->out_min, cfg->out_max);
    }

    s->integral_out = integral_trial;
    s->last_unsaturated = unsaturated;
    s->last_output = saturated;
    s->saturated = saturated != unsaturated;
    *out = saturated;
    return true;
}

bool setpoint_ramp_init(setpoint_ramp_t *s, float initial) {
    if (!s || !finitef_ok(initial)) return false;
    s->value = initial;
    s->ready = true;
    return true;
}

bool setpoint_ramp_step(setpoint_ramp_t *s, float target,
                        float rate_up_per_s, float rate_down_per_s,
                        float dt_s, float *out) {
    if (!s || !out || !finitef_ok(target) || !finitef_ok(rate_up_per_s) ||
        !finitef_ok(rate_down_per_s) || rate_up_per_s < 0.0f ||
        rate_down_per_s < 0.0f || !finitef_ok(dt_s) || dt_s <= 0.0f)
        return false;
    if (!s->ready) {
        s->value = target;
        s->ready = true;
    } else if (target > s->value) {
        float step = rate_up_per_s * dt_s;
        s->value = (target - s->value <= step) ? target : s->value + step;
    } else if (target < s->value) {
        float step = rate_down_per_s * dt_s;
        s->value = (s->value - target <= step) ? target : s->value - step;
    }
    *out = s->value;
    return true;
}

/* ---------- Модель FOPDT, идентификация и Smith ---------- */

bool fopdt_delay_init(fopdt_delay_model_t *m, float ambient, float gain,
                      float tau_s, size_t delay_steps,
                      float initial_pv, float initial_output) {
    if (!m || !finitef_ok(ambient) || !finitef_ok(gain) ||
        !finitef_ok(tau_s) || tau_s <= 0.0f ||
        delay_steps > FOPDT_MAX_DELAY_STEPS || !finitef_ok(initial_pv) ||
        !finitef_ok(initial_output))
        return false;
    m->ambient = ambient;
    m->gain = gain;
    m->tau_s = tau_s;
    m->pv = initial_pv;
    m->delay_steps = delay_steps;
    m->head = 0;
    for (size_t i = 0; i < FOPDT_MAX_DELAY_STEPS; i++)
        m->delay_buf[i] = initial_output;
    m->ready = true;
    return true;
}

bool fopdt_delay_step(fopdt_delay_model_t *m, float output, float dt_s,
                      float *pv_out) {
    if (!m || !m->ready || !pv_out || !finitef_ok(output) ||
        !finitef_ok(dt_s) || dt_s <= 0.0f)
        return false;
    float delayed_output = output;
    if (m->delay_steps > 0) {
        delayed_output = m->delay_buf[m->head];
        m->delay_buf[m->head] = output;
        m->head = (m->head + 1U) % m->delay_steps;
    }
    /* Точная ZOH-дискретизация при постоянном входе на шаге. */
    float alpha = 1.0f - expf(-dt_s / m->tau_s);
    float target = m->ambient + m->gain * delayed_output;
    m->pv += alpha * (target - m->pv);
    *pv_out = m->pv;
    return true;
}

bool smith_predictor_init(smith_predictor_t *s, float ambient, float gain,
                          float tau_s, size_t delay_steps, float initial_pv) {
    if (!s || !finitef_ok(ambient) || !finitef_ok(gain) ||
        !finitef_ok(tau_s) || tau_s <= 0.0f ||
        delay_steps > FOPDT_MAX_DELAY_STEPS || !finitef_ok(initial_pv))
        return false;
    s->ambient = ambient;
    s->gain = gain;
    s->tau_s = tau_s;
    s->model_fast = initial_pv;
    s->delay_steps = delay_steps;
    s->head = 0;
    s->model_delayed = initial_pv;
    for (size_t i = 0; i < FOPDT_MAX_DELAY_STEPS; i++)
        s->delay_buf[i] = initial_pv;
    s->ready = true;
    return true;
}

bool smith_predictor_predict(const smith_predictor_t *s, float measured_pv,
                             float *predicted_pv) {
    if (!s || !s->ready || !predicted_pv || !finitef_ok(measured_pv))
        return false;
    *predicted_pv = measured_pv + (s->model_fast - s->model_delayed);
    return true;
}

bool smith_predictor_update(smith_predictor_t *s, float output, float dt_s) {
    if (!s || !s->ready || !finitef_ok(output) || !finitef_ok(dt_s) ||
        dt_s <= 0.0f)
        return false;
    float alpha = 1.0f - expf(-dt_s / s->tau_s);
    float target = s->ambient + s->gain * output;
    s->model_fast += alpha * (target - s->model_fast);
    if (s->delay_steps == 0) {
        s->model_delayed = s->model_fast;
    } else {
        s->model_delayed = s->delay_buf[s->head];
        s->delay_buf[s->head] = s->model_fast;
        s->head = (s->head + 1U) % s->delay_steps;
    }
    return true;
}

bool smith_predictor_model_error(const smith_predictor_t *s,
                                 float measured_pv, float *error) {
    if (!s || !s->ready || !error || !finitef_ok(measured_pv)) return false;
    *error = measured_pv - s->model_delayed;
    return true;
}

static bool crossing_time(const step_sample_t *samples, size_t count,
                          float start_time_s, float level, float direction,
                          float *time_out) {
    for (size_t i = 0; i < count; i++) {
        if (samples[i].t_s < start_time_s) continue;
        float d = (samples[i].pv - level) * direction;
        if (d >= 0.0f) {
            if (i == 0 || samples[i - 1].t_s < start_time_s) {
                *time_out = samples[i].t_s;
                return true;
            }
            float pv0 = samples[i - 1].pv;
            float pv1 = samples[i].pv;
            if (pv1 == pv0) {
                *time_out = samples[i].t_s;
                return true;
            }
            float frac = (level - pv0) / (pv1 - pv0);
            frac = clampf(frac, 0.0f, 1.0f);
            *time_out = samples[i - 1].t_s +
                        frac * (samples[i].t_s - samples[i - 1].t_s);
            return true;
        }
    }
    return false;
}

bool fopdt_estimate_step(const step_sample_t *samples, size_t count,
                         float step_time_s, float du,
                         float baseline, float final_value,
                         float noise_band, fopdt_estimate_t *out) {
    if (!samples || !out || count < 3 || !finitef_ok(step_time_s) ||
        !finitef_ok(du) || du == 0.0f || !finitef_ok(baseline) ||
        !finitef_ok(final_value) || !finitef_ok(noise_band) ||
        noise_band < 0.0f)
        return false;
    for (size_t i = 0; i < count; i++) {
        if (!finitef_ok(samples[i].t_s) || !finitef_ok(samples[i].pv))
            return false;
        if (i > 0 && samples[i].t_s <= samples[i - 1].t_s) return false;
    }
    float dy = final_value - baseline;
    if (dy == 0.0f) return false;
    float direction = signf(dy);
    /* Начало отклика: выход за шумовую полосу, но не меньше 2% полного dy.
     * Порог — компромисс: слишком малый ловит шум, большой завышает L. */
    float start_delta = fmaxf(noise_band, 0.02f * fabsf(dy));
    float start_level = baseline + direction * start_delta;
    float level63 = baseline + 0.632f * dy;
    float t_start = 0.0f, t63 = 0.0f;
    if (!crossing_time(samples, count, step_time_s, start_level, direction,
                       &t_start) ||
        !crossing_time(samples, count, step_time_s, level63, direction, &t63))
        return false;
    out->gain = dy / du;
    out->response_start_s = t_start;
    out->dead_time_s = fmaxf(0.0f, t_start - step_time_s);
    out->t63_s = t63;
    out->tau_s = t63 - step_time_s - out->dead_time_s;
    if (out->tau_s <= 0.0f) return false;
    /* Uncertain, если шум сравним с откликом или последний отсчёт ещё далёк
     * от заявленного финала: K тогда завышен/занижен вместе с tau. */
    float final_gap = fabsf(samples[count - 1].pv - final_value);
    out->uncertain = noise_band > 0.1f * fabsf(dy) ||
                     final_gap > fmaxf(noise_band, 0.05f * fabsf(dy));
    return true;
}

/* ---------- Feedforward, gain scheduling, каскад, split-range ---------- */

bool feedforward_static(float setpoint, float ambient, float gain,
                        float out_min, float out_max, float *out) {
    if (!out || !finitef_ok(setpoint) || !finitef_ok(ambient) ||
        !finitef_ok(gain) || gain == 0.0f || !finitef_ok(out_min) ||
        !finitef_ok(out_max) || out_min >= out_max)
        return false;
    *out = clampf((setpoint - ambient) / gain, out_min, out_max);
    return true;
}

bool feedforward_leadlag_init(feedforward_leadlag_t *s) {
    if (!s) return false;
    s->prev_disturbance = 0.0f;
    s->output = 0.0f;
    s->ready = false;
    return true;
}

bool feedforward_leadlag_step(feedforward_leadlag_t *s,
                              const feedforward_leadlag_cfg_t *cfg,
                              float disturbance, float dt_s, float *out) {
    if (!s || !cfg || !out || !finitef_ok(cfg->gain) ||
        !finitef_ok(cfg->lead_tau_s) || cfg->lead_tau_s < 0.0f ||
        !finitef_ok(cfg->lag_tau_s) || cfg->lag_tau_s < 0.0f ||
        !finitef_ok(cfg->out_min) || !finitef_ok(cfg->out_max) ||
        cfg->out_min >= cfg->out_max || !finitef_ok(disturbance) ||
        !finitef_ok(dt_s) || dt_s <= 0.0f)
        return false;
    if (!s->ready) {
        s->prev_disturbance = disturbance;
        s->output = clampf(cfg->gain * disturbance, cfg->out_min, cfg->out_max);
        s->ready = true;
        *out = s->output;
        return true;
    }
    /* Tustin для K*(Tlead*s+1)/(Tlag*s+1). */
    float a = 2.0f * cfg->lag_tau_s + dt_s;
    float b = dt_s - 2.0f * cfg->lag_tau_s;
    float c = 2.0f * cfg->lead_tau_s + dt_s;
    float d = dt_s - 2.0f * cfg->lead_tau_s;
    float y = (-b * s->output + cfg->gain * (c * disturbance +
                                              d * s->prev_disturbance)) / a;
    s->prev_disturbance = disturbance;
    s->output = clampf(y, cfg->out_min, cfg->out_max);
    *out = s->output;
    return true;
}

bool gain_schedule_lookup(const gain_schedule_point_t *points, size_t count,
                          float x, pid_parallel_t *out) {
    if (!points || !out || count == 0 || !finitef_ok(x)) return false;
    for (size_t i = 0; i < count; i++) {
        if (!finitef_ok(points[i].x) || !finitef_ok(points[i].gains.kp) ||
            !finitef_ok(points[i].gains.ki) || !finitef_ok(points[i].gains.kd))
            return false;
        if (i > 0 && points[i].x <= points[i - 1].x) return false;
    }
    if (x <= points[0].x) {
        *out = points[0].gains;
        return true;
    }
    if (x >= points[count - 1].x) {
        *out = points[count - 1].gains;
        return true;
    }
    for (size_t i = 0; i + 1 < count; i++) {
        if (x <= points[i + 1].x) {
            float f = (x - points[i].x) / (points[i + 1].x - points[i].x);
            out->kp = points[i].gains.kp +
                      f * (points[i + 1].gains.kp - points[i].gains.kp);
            out->ki = points[i].gains.ki +
                      f * (points[i + 1].gains.ki - points[i].gains.ki);
            out->kd = points[i].gains.kd +
                      f * (points[i + 1].gains.kd - points[i].gains.kd);
            return true;
        }
    }
    return false;
}

bool cascade_init(cascade_t *s) {
    if (!s) return false;
    pid_controller_init(&s->outer);
    pid_controller_init(&s->inner);
    s->inner_setpoint = 0.0f;
    s->inner_saturated = false;
    return true;
}

bool cascade_step(cascade_t *s, const cascade_cfg_t *cfg,
                  float outer_setpoint, float outer_pv, float inner_pv,
                  float dt_s, float *out) {
    if (!s || !cfg || !out || !finitef_ok(cfg->inner_setpoint_min) ||
        !finitef_ok(cfg->inner_setpoint_max) ||
        cfg->inner_setpoint_min >= cfg->inner_setpoint_max)
        return false;
    /* Внешний PID считаем с границами задания внутреннего контура:
     * его anti-windup видит реальное ограничение, а не бесконечность. */
    pid_controller_cfg_t outer_cfg = cfg->outer_cfg;
    outer_cfg.out_min = cfg->inner_setpoint_min;
    outer_cfg.out_max = cfg->inner_setpoint_max;
    float inner_sp = 0.0f;
    if (!pid_controller_step(&s->outer, &outer_cfg, outer_setpoint, outer_pv,
                             dt_s, &inner_sp))
        return false;
    s->inner_setpoint = inner_sp;
    if (!pid_controller_step(&s->inner, &cfg->inner_cfg, inner_sp, inner_pv,
                             dt_s, out))
        return false;
    s->inner_saturated = s->inner.saturated;
    return true;
}

bool split_range_map(float signal, float deadband, float out_max,
                     float *channel_a, float *channel_b) {
    if (!channel_a || !channel_b || !finitef_ok(signal) ||
        !finitef_ok(deadband) || deadband < 0.0f || !finitef_ok(out_max) ||
        out_max <= 0.0f)
        return false;
    float shaped = pid_error_deadband(signal, deadband);
    *channel_a = clampf(shaped, 0.0f, out_max);
    *channel_b = clampf(-shaped, 0.0f, out_max);
    return true;
}

/* ---------- Фильтры и автонастройка ---------- */

bool median_filter_3(float a, float b, float c, float *out) {
    if (!out || !finitef_ok(a) || !finitef_ok(b) || !finitef_ok(c))
        return false;
    float lo = fminf(a, fminf(b, c));
    float hi = fmaxf(a, fmaxf(b, c));
    *out = a + b + c - lo - hi;
    return true;
}

bool median_filter_5(const float v[5], float *out) {
    if (!v || !out) return false;
    float x[5];
    for (int i = 0; i < 5; i++) {
        if (!finitef_ok(v[i])) return false;
        x[i] = v[i];
    }
    for (int i = 1; i < 5; i++) {
        float key = x[i];
        int j = i - 1;
        while (j >= 0 && x[j] > key) {
            x[j + 1] = x[j];
            j--;
        }
        x[j + 1] = key;
    }
    *out = x[2];
    return true;
}

bool kalman_scalar_init(kalman_scalar_t *s) {
    if (!s) return false;
    s->value = 0.0f;
    s->covariance = 0.0f;
    s->ready = false;
    return true;
}

bool kalman_scalar_step(kalman_scalar_t *s, float measurement,
                        float process_variance_q,
                        float measurement_variance_r, float *out) {
    if (!s || !out || !finitef_ok(measurement) ||
        !finitef_ok(process_variance_q) || process_variance_q < 0.0f ||
        !finitef_ok(measurement_variance_r) || measurement_variance_r <= 0.0f)
        return false;
    if (!s->ready) {
        s->value = measurement;
        s->covariance = measurement_variance_r;
        s->ready = true;
        *out = s->value;
        return true;
    }
    float p_pred = s->covariance + process_variance_q;
    float gain = p_pred / (p_pred + measurement_variance_r);
    s->value += gain * (measurement - s->value);
    s->covariance = (1.0f - gain) * p_pred;
    *out = s->value;
    return true;
}

bool autotune_relay_gains(float relay_half_amplitude_d,
                          float pv_amplitude_a, float period_tu_s,
                          autotune_rule_t rule, pid_parallel_t *out,
                          float *ku_out) {
    if (!out || !finitef_ok(relay_half_amplitude_d) ||
        relay_half_amplitude_d <= 0.0f || !finitef_ok(pv_amplitude_a) ||
        pv_amplitude_a <= 0.0f || !finitef_ok(period_tu_s) ||
        period_tu_s <= 0.0f)
        return false;
    const float pi = 3.14159265358979323846f;
    float ku = 4.0f * relay_half_amplitude_d / (pi * pv_amplitude_a);
    float kp = 0.0f, ti = 0.0f, td = 0.0f;
    if (rule == AUTOTUNE_RULE_ZIEGLER_NICHOLS) {
        kp = 0.6f * ku;
        ti = 0.5f * period_tu_s;
        td = 0.125f * period_tu_s;
    } else if (rule == AUTOTUNE_RULE_TYREUS_LUYBEN) {
        kp = ku / 3.2f;
        ti = 2.2f * period_tu_s;
        td = period_tu_s / 6.3f;
    } else {
        return false; /* SIMC считается по модели, а не по реле */
    }
    out->kp = kp;
    out->ki = kp / ti;
    out->kd = kp * td;
    if (ku_out) *ku_out = ku;
    return true;
}

bool autotune_simc_pi(float plant_gain_k, float tau_s, float dead_time_l_s,
                      float lambda_s, pid_parallel_t *out) {
    if (!out || !finitef_ok(plant_gain_k) || plant_gain_k == 0.0f ||
        !finitef_ok(tau_s) || tau_s <= 0.0f || !finitef_ok(dead_time_l_s) ||
        dead_time_l_s < 0.0f || !finitef_ok(lambda_s))
        return false;
    float lambda = (lambda_s > 0.0f) ? lambda_s : dead_time_l_s;
    if (lambda <= 0.0f) return false;
    float kp = (1.0f / plant_gain_k) * (tau_s / (lambda + dead_time_l_s));
    float ti = fminf(tau_s, 4.0f * (lambda + dead_time_l_s));
    out->kp = kp;
    out->ki = kp / ti;
    out->kd = 0.0f;
    return true;
}

/* ---------- Запасы устойчивости ---------- */

typedef struct { float re, im; } complex_f_t;

static complex_f_t cmul(complex_f_t a, complex_f_t b) {
    complex_f_t r = {a.re * b.re - a.im * b.im,
                     a.re * b.im + a.im * b.re};
    return r;
}

static float carg_deg(complex_f_t z) {
    const float rad_to_deg = 57.2957795130823208768f;
    return atan2f(z.im, z.re) * rad_to_deg;
}

/* L(jw)=PID(jw)*K*exp(-jwL)/(1+jw*tau). Фаза задержки разворачивается
 * непрерывно: atan2 сам по себе дал бы скачки через +-180 градусов. */
static void loop_response(float w, float plant_gain_k, float tau_s,
                          float dead_time_l_s, const pid_isa_t *pid,
                          float derivative_filter_n,
                          float *magnitude, float *phase_deg) {
    complex_f_t c = {pid->kp, 0.0f};
    if (pid->ti_s > 0.0f) c.im -= pid->kp / (w * pid->ti_s);
    if (pid->td_s > 0.0f) {
        /* Kp*jwTd/(1+jwTd/N) */
        float x = w * pid->td_s;
        float denom = 1.0f + (x / derivative_filter_n) *
                                 (x / derivative_filter_n);
        c.re += pid->kp * x * x / (derivative_filter_n * denom);
        c.im += pid->kp * x / denom;
    }
    float denom = 1.0f + (w * tau_s) * (w * tau_s);
    complex_f_t plant = {plant_gain_k / denom,
                         -plant_gain_k * w * tau_s / denom};
    complex_f_t z = cmul(c, plant);
    *magnitude = sqrtf(z.re * z.re + z.im * z.im);
    const float rad_to_deg = 57.2957795130823208768f;
    *phase_deg = carg_deg(z) - w * dead_time_l_s * rad_to_deg;
    /* Привести фазу к окрестности непрерывной ветви около -180..0:
     * задержка может увести её ниже -360, это честно для запасов. */
}

bool stability_margins_fopdt_pid(float plant_gain_k, float tau_s,
                                 float dead_time_l_s,
                                 const pid_isa_t *pid,
                                 float derivative_filter_n,
                                 stability_margins_t *out) {
    if (!pid || !out || !finitef_ok(plant_gain_k) || plant_gain_k == 0.0f ||
        !finitef_ok(tau_s) || tau_s <= 0.0f || !finitef_ok(dead_time_l_s) ||
        dead_time_l_s < 0.0f || !finitef_ok(pid->kp) ||
        !finitef_ok(pid->ti_s) || pid->ti_s < 0.0f ||
        !finitef_ok(pid->td_s) || pid->td_s < 0.0f ||
        !finitef_ok(derivative_filter_n) || derivative_filter_n <= 0.0f ||
        plant_gain_k * pid->kp <= 0.0f)
        return false; /* знак обратного действия сворачивают в Kp/K до расчёта */
    out->gain_crossover_rad_s = 0.0f;
    out->phase_margin_deg = 0.0f;
    out->phase_crossover_rad_s = 0.0f;
    out->gain_margin_db = 0.0f;
    out->have_gain_crossover = false;
    out->have_phase_crossover = false;

    /* Сканирование по логарифму частоты вокруг масштабов 1/tau и 1/L. */
    float scale = tau_s + dead_time_l_s;
    float w_min = 1.0e-4f / scale;
    float w_max = 1.0e4f / scale;
    const int steps = 4000;
    float log_min = logf(w_min);
    float log_step = (logf(w_max) - log_min) / (float)steps;
    float prev_w = w_min, prev_mag = 0.0f, prev_phase = 0.0f;
    loop_response(prev_w, plant_gain_k, tau_s, dead_time_l_s, pid,
                  derivative_filter_n, &prev_mag, &prev_phase);
    for (int i = 1; i <= steps; i++) {
        float w = expf(log_min + log_step * (float)i);
        float mag = 0.0f, phase = 0.0f;
        loop_response(w, plant_gain_k, tau_s, dead_time_l_s, pid,
                      derivative_filter_n, &mag, &phase);
        if (!out->have_gain_crossover && prev_mag >= 1.0f && mag < 1.0f) {
            float f = (logf(prev_mag)) / (logf(prev_mag) - logf(mag));
            out->gain_crossover_rad_s = prev_w * powf(w / prev_w, f);
            float m2 = 0.0f, p2 = 0.0f;
            loop_response(out->gain_crossover_rad_s, plant_gain_k, tau_s,
                          dead_time_l_s, pid, derivative_filter_n, &m2, &p2);
            out->phase_margin_deg = 180.0f + p2;
            out->have_gain_crossover = true;
        }
        if (!out->have_phase_crossover && prev_phase > -180.0f &&
            phase <= -180.0f) {
            float f = (-180.0f - prev_phase) / (phase - prev_phase);
            out->phase_crossover_rad_s = prev_w * powf(w / prev_w, f);
            float m2 = 0.0f, p2 = 0.0f;
            loop_response(out->phase_crossover_rad_s, plant_gain_k, tau_s,
                          dead_time_l_s, pid, derivative_filter_n, &m2, &p2);
            out->gain_margin_db = -20.0f * log10f(m2);
            out->have_phase_crossover = true;
        }
        if (out->have_gain_crossover && out->have_phase_crossover) break;
        prev_w = w;
        prev_mag = mag;
        prev_phase = phase;
    }
    return true;
}

/* ---------- Диагностика лога ---------- */

bool log_metrics_compute(const step_sample_t *samples, size_t count,
                         float setpoint, float tolerance,
                         const float *outputs, float out_min, float out_max,
                         int step_direction, log_metrics_t *out) {
    if (!samples || !out || count < 2 || !finitef_ok(setpoint) ||
        !finitef_ok(tolerance) || tolerance < 0.0f ||
        (outputs && (!finitef_ok(out_min) || !finitef_ok(out_max) ||
                     out_min >= out_max)))
        return false;
    for (size_t i = 0; i < count; i++) {
        if (!finitef_ok(samples[i].t_s) || !finitef_ok(samples[i].pv))
            return false;
        if (i > 0 && samples[i].t_s <= samples[i - 1].t_s) return false;
        if (outputs && !finitef_ok(outputs[i])) return false;
    }
    out->iae = 0.0f;
    out->ise = 0.0f;
    out->max_abs_error = 0.0f;
    out->overshoot = 0.0f;
    out->settling_time_s = -1.0f;
    out->saturation_fraction = 0.0f;
    out->error_zero_crossings = 0;

    size_t saturated = 0;
    size_t last_outside = count; /* count = никогда не выходил */
    for (size_t i = 0; i < count; i++) {
        float e = setpoint - samples[i].pv;
        if (fabsf(e) > out->max_abs_error) out->max_abs_error = fabsf(e);
        if (fabsf(e) > tolerance) last_outside = i;
        if (step_direction > 0) {
            float over = samples[i].pv - setpoint;
            if (over > out->overshoot) out->overshoot = over;
        } else if (step_direction < 0) {
            float over = setpoint - samples[i].pv;
            if (over > out->overshoot) out->overshoot = over;
        }
        if (outputs && (outputs[i] <= out_min || outputs[i] >= out_max))
            saturated++;
        if (i > 0) {
            float dt = samples[i].t_s - samples[i - 1].t_s;
            float e0 = setpoint - samples[i - 1].pv;
            out->iae += 0.5f * (fabsf(e0) + fabsf(e)) * dt;
            out->ise += 0.5f * (e0 * e0 + e * e) * dt;
            if ((e0 > 0.0f && e < 0.0f) || (e0 < 0.0f && e > 0.0f))
                out->error_zero_crossings++;
        }
    }
    if (outputs) out->saturation_fraction = (float)saturated / (float)count;
    if (last_outside == count) {
        out->settling_time_s = 0.0f;
    } else if (last_outside + 1 < count) {
        out->settling_time_s = samples[last_outside + 1].t_s - samples[0].t_s;
    }
    return true;
}
