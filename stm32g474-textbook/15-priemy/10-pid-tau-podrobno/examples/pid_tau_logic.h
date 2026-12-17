#ifndef PID_TAU_LOGIC_H
#define PID_TAU_LOGIC_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

/*
 * Чистая логика подробного раздела PID/ТАУ: без HAL, регистров и глобальных
 * состояний. Единицы задаёт вызывающий код, но они обязаны быть согласованы:
 * PV/SP в одной шкале, выход в своей, время в секундах.
 *
 * Обозначения раздела: tau — постоянная времени объекта, L — чистая задержка.
 * Не путать с частью литературы, где tau обозначает именно задержку.
 */

/* ---------- Формы PID: parallel, ISA/ideal, series/interacting ---------- */

/* Parallel: u = Kp*e + Ki*integral(e dt) + Kd*de/dt. */
typedef struct {
    float kp; /* выход / единица ошибки */
    float ki; /* выход / (единица ошибки * секунда) */
    float kd; /* выход / (единица ошибки / секунда) */
} pid_parallel_t;

/* ISA/ideal: u = Kp*(e + integral(e dt)/Ti + Td*de/dt). Ti/Td в секундах.
 * Ti <= 0 означает выключенный интеграл, Td <= 0 — выключенную D-часть. */
typedef struct {
    float kp;
    float ti_s;
    float td_s;
} pid_isa_t;

/* Series/interacting: Kp'*(1 + 1/(Ti'*s))*(1 + Td'*s).
 * Это не та же запись с другими именами: Ti' и Td' взаимодействуют. */
typedef struct {
    float kp;
    float ti_s;
    float td_s;
} pid_series_t;

bool pid_isa_to_parallel(const pid_isa_t *in, pid_parallel_t *out);
bool pid_parallel_to_isa(const pid_parallel_t *in, pid_isa_t *out);
bool pid_series_to_parallel(const pid_series_t *in, pid_parallel_t *out);
/* Обратный переход существует в вещественных Ti'/Td' только при Ti >= 4*Td. */
bool pid_parallel_to_series(const pid_parallel_t *in, pid_series_t *out);

/* ---------- Дискретный PID с практическими приёмами ---------- */

typedef enum {
    PID_AW_BACK_CALCULATION = 0, /* интеграл тянется к насыщенному выходу */
    PID_AW_CONDITIONAL,          /* не интегрировать дальше в насыщение */
    PID_AW_CLAMP_ONLY            /* только ограничение I; слабый вариант */
} pid_anti_windup_t;

typedef struct {
    pid_parallel_t gains;
    float out_min;
    float out_max;
    float bias;              /* рабочая точка/feedforward, добавляется аддитивно */
    float setpoint_weight_b; /* P: Kp*(b*SP - PV), обычно 0..1 */
    float derivative_weight_c;/* D по PV-c*SP: 0=по измерению, 1=по ошибке */
    float derivative_filter_tau_s; /* Tf фильтра D; 0 = без фильтра */
    float tracking_time_s;   /* Tt back-calculation; <=0 -> автооценка */
    float integral_min;      /* границы I-составляющей в единицах выхода */
    float integral_max;
    float error_deadband;    /* непрерывная мёртвая зона ошибки, >=0 */
    bool freeze_integral_in_deadband;
    pid_anti_windup_t anti_windup;
} pid_controller_cfg_t;

typedef struct {
    float integral_out;      /* I-составляющая сразу в единицах выхода */
    float derivative_out;    /* отфильтрованная D-составляющая выхода */
    float prev_derivative_input; /* PV - c*SP на прошлом шаге */
    bool ready;
    bool saturated;
    float last_unsaturated;
    float last_output;
} pid_controller_t;

bool pid_controller_init(pid_controller_t *s);
/* Bumpless: подобрать I так, чтобы при текущих SP/PV выход был target_out.
 * D при этом сбрасывается; вызывающий код передаёт фактический выход. */
bool pid_controller_bumpless(pid_controller_t *s,
                             const pid_controller_cfg_t *cfg,
                             float setpoint, float pv, float target_out);
bool pid_controller_step(pid_controller_t *s,
                         const pid_controller_cfg_t *cfg,
                         float setpoint, float pv, float dt_s,
                         float *out);

/* Непрерывная мёртвая зона: внутри 0, снаружи e-sign(e)*deadband.
 * В отличие от жёсткого if, на границе нет скачка ошибки. */
float pid_error_deadband(float error, float deadband);

/* Рампа задания: скорость в единицах SP/секунду, отдельно вверх и вниз. */
typedef struct {
    float value;
    bool ready;
} setpoint_ramp_t;

bool setpoint_ramp_init(setpoint_ramp_t *s, float initial);
bool setpoint_ramp_step(setpoint_ramp_t *s, float target,
                        float rate_up_per_s, float rate_down_per_s,
                        float dt_s, float *out);

/* ---------- Модель FOPDT, идентификация и Smith ---------- */

/* tau*dPV/dt + PV = ambient + K*u(t-L). Задержка — кольцевой буфер входа. */
#define FOPDT_MAX_DELAY_STEPS 512U
typedef struct {
    float ambient;
    float gain;       /* K: единица PV / единица выхода */
    float tau_s;
    float pv;
    float delay_buf[FOPDT_MAX_DELAY_STEPS];
    size_t delay_steps;
    size_t head;
    bool ready;
} fopdt_delay_model_t;

bool fopdt_delay_init(fopdt_delay_model_t *m, float ambient, float gain,
                      float tau_s, size_t delay_steps,
                      float initial_pv, float initial_output);
bool fopdt_delay_step(fopdt_delay_model_t *m, float output, float dt_s,
                      float *pv_out);

/* Smith: быстрая модель без L и та же модель, задержанная по выходу.
 * Порядок: predict по замеру -> PID -> update фактическим выходом. */
typedef struct {
    float ambient;
    float gain;
    float tau_s;
    float model_fast;
    float delay_buf[FOPDT_MAX_DELAY_STEPS];
    size_t delay_steps;
    size_t head;
    float model_delayed;
    bool ready;
} smith_predictor_t;

bool smith_predictor_init(smith_predictor_t *s, float ambient, float gain,
                          float tau_s, size_t delay_steps, float initial_pv);
bool smith_predictor_predict(const smith_predictor_t *s, float measured_pv,
                             float *predicted_pv);
bool smith_predictor_update(smith_predictor_t *s, float output, float dt_s);
/* Расхождение задержанной модели и замера: контроль, что Smith не врёт. */
bool smith_predictor_model_error(const smith_predictor_t *s,
                                 float measured_pv, float *error);

/* Оценка FOPDT по логу step-теста. Время монотонно, секунды.
 * baseline/final задаёт вызывающий код по установившимся участкам;
 * функция не выдумывает финал, если объект его не достиг. */
typedef struct {
    float t_s;
    float pv;
} step_sample_t;

typedef struct {
    float gain;
    float tau_s;
    float dead_time_s;
    float response_start_s;
    float t63_s;
    bool uncertain;
} fopdt_estimate_t;

bool fopdt_estimate_step(const step_sample_t *samples, size_t count,
                         float step_time_s, float du,
                         float baseline, float final_value,
                         float noise_band, fopdt_estimate_t *out);

/* ---------- Feedforward, gain scheduling, каскад ---------- */

/* Статический feedforward рабочей точки: u=(SP-ambient)/K. */
bool feedforward_static(float setpoint, float ambient, float gain,
                        float out_min, float out_max, float *out);

/* Динамический feedforward lead-lag по измеренному возмущению:
 * Uff(s)/D(s) = Kff*(Tlead*s+1)/(Tlag*s+1), дискретизация Tustin. */
typedef struct {
    float gain;
    float lead_tau_s;
    float lag_tau_s;
    float out_min;
    float out_max;
} feedforward_leadlag_cfg_t;

typedef struct {
    float prev_disturbance;
    float output;
    bool ready;
} feedforward_leadlag_t;

bool feedforward_leadlag_init(feedforward_leadlag_t *s);
bool feedforward_leadlag_step(feedforward_leadlag_t *s,
                              const feedforward_leadlag_cfg_t *cfg,
                              float disturbance, float dt_s, float *out);

/* Gain scheduling: таблица по рабочей точке, линейная интерполяция.
 * Точки x строго возрастают; за краями — крайний набор, без экстраполяции. */
typedef struct {
    float x;
    pid_parallel_t gains;
} gain_schedule_point_t;

bool gain_schedule_lookup(const gain_schedule_point_t *points, size_t count,
                          float x, pid_parallel_t *out);

/* Каскад: внешний PID выдаёт задание внутреннему, внутренний — выход.
 * Задание внутреннего ограничивается; при насыщении внутреннего внешний
 * интеграл не накручивается дальше в ту же сторону. Это защита от windup
 * внешнего контура, а не замена anti-windup каждого PID. */
typedef struct {
    pid_controller_cfg_t outer_cfg;
    pid_controller_cfg_t inner_cfg;
    float inner_setpoint_min;
    float inner_setpoint_max;
} cascade_cfg_t;

typedef struct {
    pid_controller_t outer;
    pid_controller_t inner;
    float inner_setpoint;
    bool inner_saturated;
} cascade_t;

bool cascade_init(cascade_t *s);
bool cascade_step(cascade_t *s, const cascade_cfg_t *cfg,
                  float outer_setpoint, float outer_pv, float inner_pv,
                  float dt_s, float *out);

/* Split-range: один знаковый сигнал -> два выхода с мёртвой зоной.
 * Положительный сигнал — канал A, отрицательный — канал B. Функция только
 * раскладывает сигнал; взаимная блокировка/выдержка — слой приложения. */
bool split_range_map(float signal, float deadband, float out_max,
                     float *channel_a, float *channel_b);

/* ---------- Фильтры измерения и автонастройка ---------- */

bool median_filter_3(float a, float b, float c, float *out);
bool median_filter_5(const float v[5], float *out);

/* Скалярный Kalman случайного блуждания. Q/R — дисперсии на шаг/замер.
 * Для состояния со скоростью нужен другой фильтр; здесь честно только PV. */
typedef struct {
    float value;
    float covariance;
    bool ready;
} kalman_scalar_t;

bool kalman_scalar_init(kalman_scalar_t *s);
bool kalman_scalar_step(kalman_scalar_t *s, float measurement,
                        float process_variance_q,
                        float measurement_variance_r, float *out);

typedef enum {
    AUTOTUNE_RULE_ZIEGLER_NICHOLS = 0, /* агрессивный */
    AUTOTUNE_RULE_TYREUS_LUYBEN,       /* мягче для тепловых объектов */
    AUTOTUNE_RULE_SIMC_FOPDT           /* PI по модели FOPDT */
} autotune_rule_t;

/* Релейный опыт: d — половина размаха реле, a — амплитуда PV, Tu — период.
 * Гистерезис реле в формулу Ku напрямую не входит, но искажает опыт:
 * амплитуда должна быть заметно больше гистерезиса и шума. */
bool autotune_relay_gains(float relay_half_amplitude_d,
                          float pv_amplitude_a, float period_tu_s,
                          autotune_rule_t rule, pid_parallel_t *out,
                          float *ku_out);
/* SIMC PI: Kp=(1/K)*tau/(lambda+L), Ti=min(tau,4*(lambda+L)).
 * lambda_s <= 0 означает lambda=L; при L=0 нужен явный lambda > 0. */
bool autotune_simc_pi(float plant_gain_k, float tau_s, float dead_time_l_s,
                      float lambda_s, pid_parallel_t *out);

/* ---------- Устойчивость и диагностика лога ---------- */

typedef struct {
    float gain_crossover_rad_s;  /* |L(jw)|=1 */
    float phase_margin_deg;      /* 180 + phase на gain crossover */
    float phase_crossover_rad_s; /* phase=-180 градусов */
    float gain_margin_db;        /* -20log10|L| на phase crossover */
    bool have_gain_crossover;
    bool have_phase_crossover;
} stability_margins_t;

/* Запасы разомкнутого контура ISA PID + FOPDT. D-фильтр: Td/(1+Td*s/N).
 * Setpoint weighting на запасы не влияет и здесь не учитывается. */
bool stability_margins_fopdt_pid(float plant_gain_k, float tau_s,
                                 float dead_time_l_s,
                                 const pid_isa_t *pid,
                                 float derivative_filter_n,
                                 stability_margins_t *out);

typedef struct {
    float iae;              /* integral |e| dt */
    float ise;              /* integral e^2 dt */
    float max_abs_error;
    float overshoot;        /* в единицах PV, знак по направлению скачка */
    float settling_time_s;  /* от первого отсчёта; -1, если не установился */
    float saturation_fraction; /* доля отсчётов на границах выхода */
    size_t error_zero_crossings;
} log_metrics_t;

/* Метрики переходного процесса. tolerance — полоса установления вокруг SP.
 * step_direction: +1 рост к заданию, -1 снижение; 0 — overshoot не считать. */
bool log_metrics_compute(const step_sample_t *samples, size_t count,
                         float setpoint, float tolerance,
                         const float *outputs, float out_min, float out_max,
                         int step_direction, log_metrics_t *out);

#endif
