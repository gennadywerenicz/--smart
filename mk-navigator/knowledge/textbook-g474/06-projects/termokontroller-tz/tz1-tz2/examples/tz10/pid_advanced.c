#include "pid_advanced.h"
#include <math.h>
#include <string.h>

static bool finite_pos(float v) { return isfinite(v) && v > 0.0f; }

bool fopdt_model_init(fopdt_model_t *m, float ambient_deg,
                      float gain_deg_per_permille, float tau_s,
                      float initial_deg)
{
    if (m == NULL || !isfinite(ambient_deg) || !isfinite(initial_deg))
        return false;
    if (!finite_pos(gain_deg_per_permille) || !finite_pos(tau_s)) return false;
    m->ambient_deg = ambient_deg;
    m->gain_deg_per_permille = gain_deg_per_permille;
    m->tau_s = tau_s;
    m->temp_deg = initial_deg;
    return true;
}

bool fopdt_model_step(fopdt_model_t *m, float output_permille, float dt_s)
{
    float target, alpha;
    if (m == NULL || !isfinite(output_permille) || !finite_pos(dt_s))
        return false;
    target = m->ambient_deg + m->gain_deg_per_permille * output_permille;
    alpha = 1.0f - expf(-dt_s / m->tau_s); /* точная дискретизация ZOH */
    m->temp_deg += (target - m->temp_deg) * alpha;
    return isfinite(m->temp_deg);
}

bool feedforward_permille(float setpoint_deg, float ambient_deg,
                          float gain_deg_per_permille,
                          float out_min, float out_max, float *out)
{
    float u;
    if (out == NULL || !isfinite(setpoint_deg) || !isfinite(ambient_deg))
        return false;
    if (!finite_pos(gain_deg_per_permille)) return false;
    if (!isfinite(out_min) || !isfinite(out_max) || out_min > out_max)
        return false;
    u = (setpoint_deg - ambient_deg) / gain_deg_per_permille;
    if (u < out_min) u = out_min;
    if (u > out_max) u = out_max;
    *out = u;
    return true;
}

bool smith_init(smith_t *s, float ambient_deg, float gain_deg_per_permille,
                float tau_s, size_t delay_steps, float initial_deg)
{
    if (s == NULL || delay_steps == 0 || delay_steps > SMITH_MAX_DELAY_STEPS)
        return false;
    memset(s, 0, sizeof(*s));
    if (!fopdt_model_init(&s->model, ambient_deg, gain_deg_per_permille,
                          tau_s, initial_deg))
        return false;
    for (size_t i = 0; i < delay_steps; i++) s->delay_buf[i] = initial_deg;
    s->delay_steps = delay_steps;
    s->delayed_deg = initial_deg;
    s->ready = true;
    return true;
}

bool smith_predict(const smith_t *s, float measured_deg, float *predicted_deg)
{
    if (s == NULL || !s->ready || predicted_deg == NULL ||
        !isfinite(measured_deg))
        return false;
    *predicted_deg = measured_deg + (s->model.temp_deg - s->delayed_deg);
    return isfinite(*predicted_deg);
}

bool smith_update(smith_t *s, float output_permille, float dt_s)
{
    if (s == NULL || !s->ready) return false;
    if (!fopdt_model_step(&s->model, output_permille, dt_s)) return false;
    s->delayed_deg = s->delay_buf[s->head];
    s->delay_buf[s->head] = s->model.temp_deg;
    s->head = (s->head + 1U) % s->delay_steps;
    return true;
}

bool kalman_temp_init(kalman_temp_t *k, float q_temp, float q_rate, float r)
{
    if (k == NULL) return false;
    if (!isfinite(q_temp) || !isfinite(q_rate) || !finite_pos(r)) return false;
    if (q_temp < 0.0f || q_rate < 0.0f) return false;
    memset(k, 0, sizeof(*k));
    k->q_temp = q_temp;
    k->q_rate = q_rate;
    k->r = r;
    return true;
}

bool kalman_temp_step(kalman_temp_t *k, float measured_deg, float dt_s)
{
    float p00, p01, p11, y, s_den, k0, k1;
    if (k == NULL || !isfinite(measured_deg) || !finite_pos(dt_s))
        return false;
    if (!k->ready) {
        k->temp_deg = measured_deg;
        k->rate_deg_s = 0.0f;
        k->p00 = k->r;
        k->p01 = 0.0f;
        k->p11 = k->q_rate > 0.0f ? k->q_rate : 1.0f;
        k->ready = true;
        return true;
    }
    /* Predict: T += rate*dt; P = F P F^T + Q, F=[[1,dt],[0,1]]. */
    k->temp_deg += k->rate_deg_s * dt_s;
    p00 = k->p00 + 2.0f * dt_s * k->p01 + dt_s * dt_s * k->p11 + k->q_temp;
    p01 = k->p01 + dt_s * k->p11;
    p11 = k->p11 + k->q_rate;
    /* Update по замеру температуры. */
    y = measured_deg - k->temp_deg;
    s_den = p00 + k->r;
    if (!(s_den > 0.0f) || !isfinite(s_den)) return false;
    k0 = p00 / s_den;
    k1 = p01 / s_den;
    k->temp_deg += k0 * y;
    k->rate_deg_s += k1 * y;
    k->p00 = (1.0f - k0) * p00;
    k->p01 = (1.0f - k0) * p01;
    k->p11 = p11 - k1 * p01;
    return isfinite(k->temp_deg) && isfinite(k->rate_deg_s);
}
