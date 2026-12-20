#ifndef FOC_MATH_H
#define FOC_MATH_H

#include <stdbool.h>

/*
 * Чистая математика FOC без HAL, ADC и таймеров.
 * Соглашения: амплитудный масштаб Clarke, токи/напряжения — амплитуды
 * фаз, theta — электрический угол оси d относительно alpha, радианы.
 */

typedef struct {
    float alpha;
    float beta;
} foc_ab_t;

typedef struct {
    float d;
    float q;
} foc_dq_t;

typedef struct {
    float kp;
    float ki;       /* 1/с: интеграл умножается на dt внутри шага */
    float integral; /* В, вклад интегратора в выход */
} foc_pi_t;

typedef struct {
    foc_pi_t pi_d;
    foc_pi_t pi_q;
    float rs_ohm;
    float ld_h;
    float lq_h;
    float psi_f_wb; /* поток магнитов PMSM, Вб */
} foc_current_loop_t;

/* Clarke: Ia+Ib+Ic=0, Ic восстанавливается вызывающим кодом. */
foc_ab_t foc_clarke(float ia, float ib);
/* Park при theta оси d. */
foc_dq_t foc_park(foc_ab_t ab, float theta_rad);
/* Обратный Park: Vd/Vq -> Valpha/Vbeta. */
foc_ab_t foc_inv_park(foc_dq_t dq, float theta_rad);

/* Ограничить вектор напряжения; true, если было масштабирование. */
bool foc_limit_voltage_vector(foc_dq_t *v, float vmax);
/* Ограничить задание тока кругом Imax; true, если резали. */
bool foc_limit_current_ref(foc_dq_t *i_ref, float imax);

/*
 * SVPWM через min-max injection. Вход сначала ограничивается
 * Vdc/sqrt(3). duty[3] в диапазоне 0..1. false при Vdc<=0.
 */
bool foc_svpwm_duty(foc_ab_t v_ab, float vdc, float duty[3]);

/* Стартовая настройка PI по полосе wb, рад/с. */
void foc_pi_tune(foc_current_loop_t *loop, float bandwidth_rad_s);

/*
 * Один шаг токового контура PMSM.
 * omega_e — электрическая скорость, рад/с, не обороты/мин.
 * Возвращает Vd/Vq после векторного лимита; интеграторы откатываются
 * back-calculation к фактически выданному напряжению.
 */
foc_dq_t foc_current_step(foc_current_loop_t *loop,
                          foc_dq_t i_ref,
                          foc_dq_t i_meas,
                          float omega_e_rad_s,
                          float vdc,
                          float dt_s);

/* Оценки для автоидентификации: чистые формулы, измерение снаружи. */
/* Rs линии по наклону V(I) между двумя точками; NaN при вырождении. */
float foc_estimate_rs_line(float v1, float i1, float v2, float i2);
/* L по импульсу с поправкой на Rs*Iavg; NaN при dI около нуля. */
float foc_estimate_inductance(float v_applied, float rs_ohm,
                              float i_avg, float dt_s, float di);
/* Поток PMSM по фазной амплитуде BEMF и электрической скорости. */
float foc_estimate_flux(float v_phase_peak, float omega_e_rad_s);

#endif
