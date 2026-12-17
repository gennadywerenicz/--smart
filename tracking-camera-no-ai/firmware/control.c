#include "control.h"
#include "board_config.h"

#include <string.h>

/* Шум измерения центроида: пятно на сетке шага 2 дрожит на ~1-2 пикселя.
 * Шум процесса: ускорение пятна, пиксели/сек^2, подбирать на стенде. */
#define MEAS_VAR_PX2   4.0f
#define PROC_ACCEL_PX_S2 900.0f

static float clampf(float v, float lo, float hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

static int32_t clamp_i32(int32_t v, int32_t lo, int32_t hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

static void kalman_predict(KalmanAxis *k, float dt)
{
    if (!k->init || dt <= 0.0f)
        return;
    k->pos += k->vel * dt;
    /* P = F P F' + Q, F = [[1, dt], [0, 1]], Q от белого ускорения. */
    float p00 = k->p00 + 2.0f * dt * k->p01 + dt * dt * k->p11;
    float p01 = k->p01 + dt * k->p11;
    float p11 = k->p11;
    float q = PROC_ACCEL_PX_S2;
    p00 += q * dt * dt * dt * dt * 0.25f;
    p01 += q * dt * dt * dt * 0.5f;
    p11 += q * dt * dt;
    k->p00 = p00;
    k->p01 = p01;
    k->p11 = p11;
}

static void kalman_update(KalmanAxis *k, float meas)
{
    if (!k->init) {
        k->pos = meas;
        k->vel = 0.0f;
        k->p00 = MEAS_VAR_PX2;
        k->p01 = 0.0f;
        k->p11 = 100.0f;
        k->init = true;
        return;
    }
    float s = k->p00 + MEAS_VAR_PX2;
    float k0 = k->p00 / s;
    float k1 = k->p01 / s;
    float innov = meas - k->pos;
    k->pos += k0 * innov;
    k->vel += k1 * innov;
    float p00 = (1.0f - k0) * k->p00;
    float p01 = (1.0f - k0) * k->p01;
    float p11 = k->p11 - k1 * k->p01;
    k->p00 = p00;
    k->p01 = p01;
    k->p11 = p11;
}

/* Предсказанная позиция через horizon_s, состояние не трогаем. */
static float kalman_ahead(const KalmanAxis *k, float horizon_s)
{
    return k->pos + k->vel * horizon_s;
}

void control_init(TrackControl *c)
{
    memset(c, 0, sizeof(*c));
}

bool control_update(TrackControl *c, float cx, float cy,
                    uint16_t cam_w, uint16_t cam_h,
                    float fov_x_deg, float dt_s, uint32_t now_ms)
{
    if (cam_w == 0 || cam_h == 0 || fov_x_deg <= 0.0f)
        return false;
    if (dt_s <= 0.0f || dt_s > 1.0f)
        dt_s = 0.05f; /* битая метка времени не должна ломать фильтр */

    kalman_predict(&c->x, dt_s);
    kalman_predict(&c->y, dt_s);
    kalman_update(&c->x, cx);
    kalman_update(&c->y, cy);

    float horizon = CONTROL_PREDICT_MS / 1000.0f;
    float err_x_px = kalman_ahead(&c->x, horizon) - cam_w * 0.5f;
    float err_y_px = kalman_ahead(&c->y, horizon) - cam_h * 0.5f;
    if (err_x_px > -CONTROL_DEADBAND_PX && err_x_px < CONTROL_DEADBAND_PX)
        err_x_px = 0.0f;
    if (err_y_px > -CONTROL_DEADBAND_PX && err_y_px < CONTROL_DEADBAND_PX)
        err_y_px = 0.0f;

    /* Пиксели в градусы пеленга. Вертикальный FOV из горизонтального
     * через соотношение сторон: приближение для малых углов, для
     * пятна у центра кадра его хватает. */
    float deg_per_px_x = fov_x_deg / (float)cam_w;
    float deg_per_px_y = deg_per_px_x; /* квадратный пиксель */
    float step_x = clampf(CONTROL_KP * err_x_px * deg_per_px_x * 1000.0f,
                          -(float)CONTROL_MAX_STEP_MDEG,
                          (float)CONTROL_MAX_STEP_MDEG);
    float step_y = clampf(CONTROL_KP * err_y_px * deg_per_px_y * 1000.0f,
                          -(float)CONTROL_MAX_STEP_MDEG,
                          (float)CONTROL_MAX_STEP_MDEG);

    /* Камера стоит на голове: цель правее центра - голову правее.
     * Знаки осей зависят от монтажа серво, см. PAN_SIGN/TILT_SIGN. */
    c->pan_mdeg = clamp_i32(c->pan_mdeg + (int32_t)(PAN_SIGN * step_x),
                            PAN_MIN_MDEG, PAN_MAX_MDEG);
    c->tilt_mdeg = clamp_i32(c->tilt_mdeg + (int32_t)(TILT_SIGN * step_y),
                             TILT_MIN_MDEG, TILT_MAX_MDEG);
    c->last_seen_ms = now_ms;
    c->have_target = true;
    return true;
}

void control_no_target(TrackControl *c, uint32_t now_ms)
{
    if (!c->have_target)
        return;
    if (now_ms - c->last_seen_ms <= LOST_HOLD_MS)
        return; /* короткая потеря: стоим, пятно может вернуться */
    /* Долгая потеря: плавно в центр, фильтр сбрасываем, чтобы старый
     * прогноз не уводил голову при новом захвате. */
    c->pan_mdeg = clamp_i32(c->pan_mdeg, -2000, 2000) == c->pan_mdeg
                      ? 0
                      : c->pan_mdeg + (c->pan_mdeg > 0 ? -2000 : 2000);
    c->tilt_mdeg = clamp_i32(c->tilt_mdeg, -2000, 2000) == c->tilt_mdeg
                       ? 0
                       : c->tilt_mdeg + (c->tilt_mdeg > 0 ? -2000 : 2000);
    if (c->pan_mdeg == 0 && c->tilt_mdeg == 0) {
        c->have_target = false;
        c->x.init = false;
        c->y.init = false;
    }
}
