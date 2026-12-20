#include "foc_math.h"

#include <math.h>

static const float SQRT3 = 1.7320508075688772f;
static const float INV_SQRT3 = 0.5773502691896258f;

foc_ab_t foc_clarke(float ia, float ib)
{
    foc_ab_t out;
    out.alpha = ia;
    out.beta = (ia + 2.0f * ib) * INV_SQRT3;
    return out;
}

foc_dq_t foc_park(foc_ab_t ab, float theta_rad)
{
    float c = cosf(theta_rad);
    float s = sinf(theta_rad);
    foc_dq_t out;
    out.d = ab.alpha * c + ab.beta * s;
    out.q = -ab.alpha * s + ab.beta * c;
    return out;
}

foc_ab_t foc_inv_park(foc_dq_t dq, float theta_rad)
{
    float c = cosf(theta_rad);
    float s = sinf(theta_rad);
    foc_ab_t out;
    out.alpha = dq.d * c - dq.q * s;
    out.beta = dq.d * s + dq.q * c;
    return out;
}

bool foc_limit_voltage_vector(foc_dq_t *v, float vmax)
{
    if (vmax <= 0.0f) {
        v->d = 0.0f;
        v->q = 0.0f;
        return true;
    }
    float mag = sqrtf(v->d * v->d + v->q * v->q);
    if (mag <= vmax || mag == 0.0f) {
        return false;
    }
    float k = vmax / mag;
    v->d *= k;
    v->q *= k;
    return true;
}

bool foc_limit_current_ref(foc_dq_t *i_ref, float imax)
{
    /* Та же геометрия круга, что и у вектора напряжения. */
    foc_dq_t tmp = *i_ref;
    bool limited = foc_limit_voltage_vector(&tmp, imax);
    *i_ref = tmp;
    return limited;
}

bool foc_svpwm_duty(foc_ab_t v_ab, float vdc, float duty[3])
{
    if (vdc <= 0.0f) {
        duty[0] = duty[1] = duty[2] = 0.5f;
        return false;
    }

    /* Линейный предел SVPWM по амплитуде фазного напряжения. */
    foc_dq_t v = {v_ab.alpha, v_ab.beta};
    (void)foc_limit_voltage_vector(&v, vdc / SQRT3);
    v_ab.alpha = v.d;
    v_ab.beta = v.q;

    float va = v_ab.alpha;
    float vb = -0.5f * v_ab.alpha + 0.5f * SQRT3 * v_ab.beta;
    float vc = -0.5f * v_ab.alpha - 0.5f * SQRT3 * v_ab.beta;

    float vmax = fmaxf(va, fmaxf(vb, vc));
    float vmin = fminf(va, fminf(vb, vc));
    float offset = -0.5f * (vmax + vmin); /* min-max injection */

    duty[0] = 0.5f + (va + offset) / vdc;
    duty[1] = 0.5f + (vb + offset) / vdc;
    duty[2] = 0.5f + (vc + offset) / vdc;
    return true;
}

void foc_pi_tune(foc_current_loop_t *loop, float bandwidth_rad_s)
{
    loop->pi_d.kp = loop->ld_h * bandwidth_rad_s;
    loop->pi_d.ki = loop->rs_ohm * bandwidth_rad_s;
    loop->pi_q.kp = loop->lq_h * bandwidth_rad_s;
    loop->pi_q.ki = loop->rs_ohm * bandwidth_rad_s;
}

foc_dq_t foc_current_step(foc_current_loop_t *loop,
                          foc_dq_t i_ref,
                          foc_dq_t i_meas,
                          float omega_e_rad_s,
                          float vdc,
                          float dt_s)
{
    float err_d = i_ref.d - i_meas.d;
    float err_q = i_ref.q - i_meas.q;

    /* Пробный интеграл; при насыщении откатим ниже. */
    float int_d = loop->pi_d.integral + loop->pi_d.ki * err_d * dt_s;
    float int_q = loop->pi_q.integral + loop->pi_q.ki * err_q * dt_s;

    /* Feedforward: omega_e электрическая, Ld/Lq/psi из профиля. */
    float ff_d = -omega_e_rad_s * loop->lq_h * i_ref.q;
    float ff_q = omega_e_rad_s * (loop->ld_h * i_ref.d + loop->psi_f_wb);

    foc_dq_t v;
    v.d = loop->pi_d.kp * err_d + int_d + ff_d;
    v.q = loop->pi_q.kp * err_q + int_q + ff_q;

    float vmax = (vdc > 0.0f) ? (vdc / SQRT3) : 0.0f;
    bool limited = foc_limit_voltage_vector(&v, vmax);

    if (limited) {
        /*
         * Back-calculation: интегратор хранит только ту часть,
         * которая реально прошла в выданное напряжение.
         */
        loop->pi_d.integral = v.d - loop->pi_d.kp * err_d - ff_d;
        loop->pi_q.integral = v.q - loop->pi_q.kp * err_q - ff_q;
    } else {
        loop->pi_d.integral = int_d;
        loop->pi_q.integral = int_q;
    }
    return v;
}

float foc_estimate_rs_line(float v1, float i1, float v2, float i2)
{
    float di = i2 - i1;
    if (fabsf(di) < 1e-6f) {
        return NAN;
    }
    return (v2 - v1) / di;
}

float foc_estimate_inductance(float v_applied, float rs_ohm,
                              float i_avg, float dt_s, float di)
{
    if (fabsf(di) < 1e-6f || dt_s <= 0.0f) {
        return NAN;
    }
    return (v_applied - rs_ohm * i_avg) * dt_s / di;
}

float foc_estimate_flux(float v_phase_peak, float omega_e_rad_s)
{
    if (fabsf(omega_e_rad_s) < 1e-6f) {
        return NAN;
    }
    return v_phase_peak / omega_e_rad_s;
}
