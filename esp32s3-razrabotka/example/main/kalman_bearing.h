#pragma once

#include <stdbool.h>

/* Калман по пеленгу, а не выдуманная позиция 3D.
 * Состояние каждой оси: [угол цели относительно камеры, град;
 * угловая скорость цели, град/с]. Гироскоп даёт угловую скорость
 * основания: камера повернулась на +w*dt, пеленг цели в кадре
 * уменьшился на w*dt. Дистанция сюда не входит: её даёт дальномер,
 * а не площадь пятна. */

typedef struct {
    float angle_deg;
    float rate_deg_s;
    float p[2][2]; /* ковариация, связи угол-скорость сохраняются */
    bool initialized;
} kalman_axis_t;

typedef struct {
    kalman_axis_t pan;
    kalman_axis_t tilt;
    float process_noise;     /* рост неопределённости скорости */
    float measurement_noise; /* шум пеленга из камеры, град^2 */
} kalman_bearing_t;

void kalman_bearing_init(kalman_bearing_t *k, float process_noise,
                         float measurement_noise);
/* gyro_*_deg_s: скорость поворота основания, знак по монтажу IMU. */
void kalman_bearing_predict(kalman_bearing_t *k, float dt_s,
                            float gyro_pan_deg_s, float gyro_tilt_deg_s);
void kalman_bearing_update(kalman_bearing_t *k, float pan_deg, float tilt_deg);
