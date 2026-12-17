#include "priemy_logic.h"
#include <stddef.h>
static int64_t div_round(int64_t a, int64_t b) {
    if (b < 0) { a = -a; b = -b; }
    return (a >= 0) ? (a + b/2) / b : -((-a + b/2) / b);
}
bool interp_i32(int32_t x, const priemy_point_t *p, uint32_t n, int32_t *out) {
    if (!p || !out || n < 2 || x < p[0].x || x > p[n-1].x) return false;
    for (uint32_t i = 0; i + 1 < n; i++) {
        if (p[i+1].x <= p[i].x) return false;
        if (x <= p[i+1].x) {
            int64_t num = (int64_t)(x - p[i].x) * (p[i+1].y - p[i].y);
            *out = p[i].y + (int32_t)div_round(num, p[i+1].x - p[i].x);
            return true;
        }
    }
    return false;
}
bool ema_q4_step(ema_q4_t *s, int32_t x, uint16_t k, int32_t *out) {
    if (!s || !out || k == 0) return false;
    if (x > INT32_MAX/16 || x < INT32_MIN/16) return false;
    if (!s->ready) { s->y_x16 = x * 16; s->ready = true; }
    else s->y_x16 += (int32_t)div_round((int64_t)x*16 - s->y_x16, k);
    *out = (int32_t)div_round(s->y_x16, 16);
    return true;
}
bool oversample_mean_u16(const uint16_t *v, uint32_t count, uint32_t *out) {
    if (!v || !out || count == 0 || count > 256) return false;
    uint32_t sum = 0;
    for (uint32_t i = 0; i < count; i++) sum += v[i];
    *out = (sum + count/2) / count;
    return true;
}
bool hyst_step(bool state, int32_t value, int32_t on_at, int32_t off_at) {
    if (value >= on_at) return true;
    if (value <= off_at) return false;
    return state;
}
bool fault_counter_step(fault_counter_t *s, bool sample_ok,
                        uint8_t bad_needed, uint8_t good_needed) {
    if (!s) return true;
    if (bad_needed == 0) bad_needed = 1;
    if (good_needed == 0) good_needed = 1;
    if (sample_ok) {
        s->bad = 0;
        if (s->fault && ++s->good >= good_needed) { s->fault = false; s->good = 0; }
    } else {
        s->good = 0;
        if (!s->fault && ++s->bad >= bad_needed) { s->fault = true; s->bad = 0; }
    }
    return s->fault;
}
int32_t slew_step(int32_t current, int32_t target,
                  uint32_t rate_per_s, uint32_t dt_ms) {
    int64_t step = (int64_t)rate_per_s * dt_ms / 1000;
    if (step == 0 && rate_per_s && dt_ms) step = 1;
    if (target > current) return (target - current <= step) ? target : current + (int32_t)step;
    if (target < current) return (current - target <= step) ? target : current - (int32_t)step;
    return current;
}
int32_t pid_step(pid_t *s, const pid_cfg_t *cfg,
                 int32_t setpoint, int32_t meas, uint32_t dt_ms) {
    if (!s || !cfg || dt_ms == 0) return cfg ? cfg->out_min : 0;
    int64_t err = (int64_t)setpoint - meas;
    int64_t p = (int64_t)cfg->kp_x1000 * err / 1000;
    int64_t d = 0;
    if (s->ready) d = -(int64_t)cfg->kd_x1000 * (meas - s->prev_meas) / (int64_t)dt_ms;
    int64_t trial_integral = s->integral + err * (int64_t)dt_ms;
    int64_t i = (int64_t)cfg->ki_x1000 * trial_integral / 1000000;
    int64_t out = p + i + d;
    /* Условное интегрирование: в насыщении интеграл не накручиваем дальше. */
    if (!((out > cfg->out_max && err > 0) || (out < cfg->out_min && err < 0)))
        s->integral = trial_integral;
    else {
        i = (int64_t)cfg->ki_x1000 * s->integral / 1000000;
        out = p + i + d;
    }
    s->prev_meas = meas; s->ready = true;
    if (out > cfg->out_max) out = cfg->out_max;
    if (out < cfg->out_min) out = cfg->out_min;
    return (int32_t)out;
}
bool debounce_step(debounce_t *s, bool raw, uint8_t needed, bool *pressed_edge) {
    if (pressed_edge) *pressed_edge = false;
    if (!s) return false;
    if (needed == 0) needed = 1;
    if (raw == s->stable) { s->candidate = raw; s->count = 0; return s->stable; }
    if (raw != s->candidate) { s->candidate = raw; s->count = 1; }
    else if (s->count < 255) s->count++;
    if (s->count >= needed) {
        s->stable = raw; s->count = 0;
        if (pressed_edge && raw) *pressed_edge = true;
    }
    return s->stable;
}
