#ifndef TZ10_PID_ADVANCED_H
#define TZ10_PID_ADVANCED_H
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/* ТЗ-10: продвинутые приёмы поверх PID, чистая логика без HAL.
   Температура в градусах float только внутри модели/оценки; на границах
   проекта остаются x10 и промилле. Все коэффициенты — учебные параметры
   модели, не измеренный объект пользователя. */

/* Модель первого порядка с ambient offset:
     tau*dT/dt + T = ambient + K*u
   Без ambient модель врёт на рабочей точке: при u=0 предсказывает 0 C
   вместо температуры окружающей среды. */
typedef struct {
    float ambient_deg;
    float gain_deg_per_permille; /* K */
    float tau_s;
    float temp_deg;
} fopdt_model_t;

bool fopdt_model_init(fopdt_model_t *m, float ambient_deg,
                      float gain_deg_per_permille, float tau_s,
                      float initial_deg);
bool fopdt_model_step(fopdt_model_t *m, float output_permille, float dt_s);

/* Feedforward по заданию: u_ff = (SP-ambient)/K.
   Итог: u = clamp(u_ff + u_pid_correction). PID при этом настраивается
   как корректор вокруг рабочей точки. Умножать готовый PID на 0,2 без
   пересчёта Kp/Ki/Kd, anti-windup и bias нельзя: это просто другие,
   в 5 раз меньшие коэффициенты и другая динамика. */
bool feedforward_permille(float setpoint_deg, float ambient_deg,
                          float gain_deg_per_permille,
                          float out_min, float out_max, float *out);

/* Smith predictor: быстрая модель без задержки минус та же модель,
   задержанная кольцевым буфером на delay_steps шагов.
     predicted = measured + (model_fast - model_delayed)
   Буфер при инициализации заполняется начальной температурой, иначе
   первые шаги дают ложный скачок предсказания. Порядок шага:
   1) predicted по текущему замеру; 2) PID считает u;
   3) smith_update(u,dt) двигает модель и буфер. */
#define SMITH_MAX_DELAY_STEPS 256U
typedef struct {
    fopdt_model_t model;
    float delay_buf[SMITH_MAX_DELAY_STEPS];
    size_t delay_steps;
    size_t head;
    float delayed_deg;
    bool ready;
} smith_t;

bool smith_init(smith_t *s, float ambient_deg, float gain_deg_per_permille,
                float tau_s, size_t delay_steps, float initial_deg);
bool smith_predict(const smith_t *s, float measured_deg, float *predicted_deg);
bool smith_update(smith_t *s, float output_permille, float dt_s);

/* Kalman [температура, скорость], замер только температуры.
   Размерности: P00/R/Q_temp — град^2; P11/Q_rate — (град/с)^2;
   P01 — град^2/с. Q — ковариация шума процесса за один шаг при данном dt,
   не универсальная константа: при смене dt Q пересчитывают.
   Инициализация первым достоверным замером: T=z, скорость=0. */
typedef struct {
    float temp_deg;
    float rate_deg_s;
    float p00, p01, p11;
    float q_temp; /* град^2 на шаг */
    float q_rate; /* (град/с)^2 на шаг */
    float r;      /* град^2 */
    bool ready;
} kalman_temp_t;

bool kalman_temp_init(kalman_temp_t *k, float q_temp, float q_rate, float r);
bool kalman_temp_step(kalman_temp_t *k, float measured_deg, float dt_s);
#endif
