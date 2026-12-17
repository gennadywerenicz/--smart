#include "kalman_bearing.h"

#include <string.h>

static void axis_predict(kalman_axis_t *a, float dt, float gyro_deg_s, float q)
{
    if (!a->initialized || dt <= 0.0f) {
        return;
    }
    /* Цель движется со своей скоростью, камера поворачивается навстречу
     * пеленгу: относительный угол меняется на rate*dt - gyro*dt. */
    a->angle_deg += (a->rate_deg_s - gyro_deg_s) * dt;

    /* P = F P F^T + Q, F = [[1, dt], [0, 1]] */
    float p00 = a->p[0][0] + dt * (a->p[1][0] + a->p[0][1]) + dt * dt * a->p[1][1];
    float p01 = a->p[0][1] + dt * a->p[1][1];
    float p10 = a->p[1][0] + dt * a->p[1][1];
    float p11 = a->p[1][1] + q * dt;
    a->p[0][0] = p00 + q * dt * dt * dt / 3.0f;
    a->p[0][1] = p01;
    a->p[1][0] = p10;
    a->p[1][1] = p11;
}

static void axis_update(kalman_axis_t *a, float measured_deg, float r)
{
    if (!a->initialized) {
        a->angle_deg = measured_deg;
        a->rate_deg_s = 0.0f;
        a->p[0][0] = r;
        a->p[0][1] = 0.0f;
        a->p[1][0] = 0.0f;
        a->p[1][1] = 100.0f;
        a->initialized = true;
        return;
    }
    float innovation = measured_deg - a->angle_deg;
    float s = a->p[0][0] + r;
    if (s <= 0.0f) {
        return;
    }
    float k0 = a->p[0][0] / s;
    float k1 = a->p[1][0] / s;
    a->angle_deg += k0 * innovation;
    a->rate_deg_s += k1 * innovation;

    float p00 = (1.0f - k0) * a->p[0][0];
    float p01 = (1.0f - k0) * a->p[0][1];
    float p10 = a->p[1][0] - k1 * a->p[0][0];
    float p11 = a->p[1][1] - k1 * a->p[0][1];
    a->p[0][0] = p00;
    a->p[0][1] = p01;
    a->p[1][0] = p10;
    a->p[1][1] = p11;
}

void kalman_bearing_init(kalman_bearing_t *k, float process_noise,
                         float measurement_noise)
{
    memset(k, 0, sizeof(*k));
    k->process_noise = process_noise;
    k->measurement_noise = measurement_noise;
}

void kalman_bearing_predict(kalman_bearing_t *k, float dt_s,
                            float gyro_pan_deg_s, float gyro_tilt_deg_s)
{
    axis_predict(&k->pan, dt_s, gyro_pan_deg_s, k->process_noise);
    axis_predict(&k->tilt, dt_s, gyro_tilt_deg_s, k->process_noise);
}

void kalman_bearing_update(kalman_bearing_t *k, float pan_deg, float tilt_deg)
{
    axis_update(&k->pan, pan_deg, k->measurement_noise);
    axis_update(&k->tilt, tilt_deg, k->measurement_noise);
}
