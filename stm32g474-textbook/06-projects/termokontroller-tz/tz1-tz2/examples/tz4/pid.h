#ifndef TZ4_PID_H
#define TZ4_PID_H
#include <stdbool.h>
#include <stdint.h>

/* Чистый fixed-point PID ТЗ-4.
   PV/SP — десятые градуса C (600 = 60,0 C), выход — промилле 0..1000,
   dt передаётся явно в миллисекундах на каждом шаге.
   Знак охлаждения: error = PV - SP, горячее задания -> выход растёт.
   Знак нагрева обратный: error = SP - PV.
   Коэффициенты хранятся умноженными на 1000:
     kp_x1000: (промилле / градус) * 1000
     ki_x1000: (промилле / (градус*секунда)) * 1000
     kd_x1000: (промилле / (градус/секунда)) * 1000
   Внутренние суммы — тысячные промилле в int64_t, остаток не теряется. */

typedef enum {
    PID_COOLING = 1,   /* вентилятор: PV выше SP -> выход больше */
    PID_HEATING = -1   /* нагреватель: PV выше SP -> выход меньше */
} pid_direction_t;

typedef enum {
    PID_AW_CONDITIONAL = 0, /* не интегрировать глубже в насыщение */
    PID_AW_BACK_CALCULATION,
    PID_AW_BOTH
} pid_anti_windup_t;

typedef struct {
    pid_direction_t direction;
    int32_t kp_x1000;
    int32_t ki_x1000;
    int32_t kd_x1000;
    int16_t setpoint_x10;
    uint16_t out_min_permille;
    uint16_t out_max_permille;
    uint16_t output_bias_permille; /* рабочая точка/предкоррекция */
    uint16_t d_alpha_q15;          /* EMA производной, 0..32768 */
    uint16_t aw_gain_q15;          /* back-calculation, 0..32768 */
    pid_anti_windup_t anti_windup;
    uint32_t max_dt_ms;            /* больше: шаг отклоняется как недостоверный */
} pid_cfg_t;

typedef struct {
    bool ready;
    int64_t integral_milli_permille;
    int32_t prev_pv_x10;
    int64_t d_filt_milli_deg_per_s;
    uint16_t output_permille;
} pid_t;

typedef struct {
    uint16_t output_permille;
    int32_t p_milli_permille;
    int32_t i_milli_permille;
    int32_t d_milli_permille;
    bool saturated;
    bool dt_error;
} pid_out_t;

void pid_init(pid_t *s);
/* Один шаг PID. D считается по измерению PV, не по ошибке: скачок задания
   производную не дёргает. При dt=0 или dt>max_dt_ms состояние не меняется. */
bool pid_step(pid_t *s, const pid_cfg_t *cfg, int16_t pv_x10,
              uint32_t dt_ms, pid_out_t *out);
/* Bumpless tracking: пока выход задаёт forced/ручной режим, интеграл
   подстраивается так, чтобы PID при возврате в auto начал с фактического
   выхода, а не прыгнул к старому значению. */
bool pid_track_output(pid_t *s, const pid_cfg_t *cfg, int16_t pv_x10,
                      uint16_t actual_output_permille, uint32_t dt_ms);
#endif
