#include "foc_math.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static int failures = 0;

static void check_close(const char *name, float got, float want, float eps)
{
    if (!(fabsf(got - want) <= eps)) {
        printf("FAIL %s: got %.6f want %.6f\n", name, got, want);
        failures++;
    }
}

static void check_true(const char *name, bool cond)
{
    if (!cond) {
        printf("FAIL %s\n", name);
        failures++;
    }
}

int main(void)
{
    const float pi = 3.141592653589793f;

    /* Сбалансированные токи амплитуды 10 А при theta=0: Id=10, Iq=0. */
    foc_ab_t ab = foc_clarke(10.0f, -5.0f);
    check_close("clarke alpha", ab.alpha, 10.0f, 1e-5f);
    check_close("clarke beta", ab.beta, 0.0f, 1e-5f);

    /* Вектор под углом 30 градусов: Park должен дать чистую ось d. */
    float theta = pi / 6.0f;
    foc_ab_t ab2 = {10.0f * cosf(theta), 10.0f * sinf(theta)};
    foc_dq_t dq = foc_park(ab2, theta);
    check_close("park d", dq.d, 10.0f, 1e-4f);
    check_close("park q", dq.q, 0.0f, 1e-4f);

    /* Обратный Park возвращает исходный вектор. */
    foc_ab_t back = foc_inv_park(dq, theta);
    check_close("inv park alpha", back.alpha, ab2.alpha, 1e-4f);
    check_close("inv park beta", back.beta, ab2.beta, 1e-4f);

    /* SVPWM: ноль напряжения — все скважности 0.5. */
    float duty[3];
    check_true("svpwm ok", foc_svpwm_duty((foc_ab_t){0.0f, 0.0f}, 400.0f, duty));
    check_close("duty zero a", duty[0], 0.5f, 1e-6f);
    check_close("duty zero b", duty[1], 0.5f, 1e-6f);
    check_close("duty zero c", duty[2], 0.5f, 1e-6f);

    /*
     * SVPWM на пределе: Valpha=Vdc/sqrt(3), Vbeta=0.
     * Средние фазные напряжения относительно нейтрали должны
     * сохранить заданный вектор, скважности внутри 0..1.
     */
    float vdc = 400.0f;
    float vlim = vdc / 1.7320508f;
    check_true("svpwm limit ok",
               foc_svpwm_duty((foc_ab_t){vlim, 0.0f}, vdc, duty));
    for (int i = 0; i < 3; i++) {
        check_true("duty in range", duty[i] >= 0.0f && duty[i] <= 1.0f);
    }
    float va = (duty[0] - 0.5f) * vdc;
    float vb = (duty[1] - 0.5f) * vdc;
    float vc = (duty[2] - 0.5f) * vdc;
    float mean = (va + vb + vc) / 3.0f;
    check_close("svpwm va neutral", va - mean, vlim, 0.01f);
    check_close("svpwm vb neutral", vb - mean, -0.5f * vlim, 0.01f);
    check_close("svpwm vc neutral", vc - mean, -0.5f * vlim, 0.01f);

    /* Перегрузка вектора масштабируется, а не режется по осям. */
    foc_dq_t v = {300.0f, 400.0f}; /* модуль 500 */
    check_true("vector limited", foc_limit_voltage_vector(&v, 250.0f));
    check_close("vector mag", sqrtf(v.d * v.d + v.q * v.q), 250.0f, 1e-3f);
    check_close("vector ratio", v.q / v.d, 400.0f / 300.0f, 1e-5f);

    /* Круг тока задания. */
    foc_dq_t i_ref = {60.0f, 80.0f}; /* модуль 100 */
    check_true("current limited", foc_limit_current_ref(&i_ref, 50.0f));
    check_close("current mag",
                sqrtf(i_ref.d * i_ref.d + i_ref.q * i_ref.q), 50.0f, 1e-3f);

    /* PI настройка: Kp=L*wb, Ki=Rs*wb. */
    foc_current_loop_t loop = {0};
    loop.rs_ohm = 0.08f;
    loop.ld_h = 0.0004f;
    loop.lq_h = 0.0008f;
    loop.psi_f_wb = 0.12f;
    foc_pi_tune(&loop, 1000.0f);
    check_close("kp d", loop.pi_d.kp, 0.4f, 1e-6f);
    check_close("kp q", loop.pi_q.kp, 0.8f, 1e-6f);
    check_close("ki", loop.pi_d.ki, 80.0f, 1e-4f);

    /*
     * Feedforward при нулевой ошибке тока:
     * omega_e=1000, Id=0, Iq=50 -> Vd=-1000*0.0008*50=-40,
     * Vq=1000*0.12=120.
     */
    foc_dq_t out = foc_current_step(&loop, (foc_dq_t){0.0f, 50.0f},
                                    (foc_dq_t){0.0f, 50.0f},
                                    1000.0f, 400.0f, 0.0001f);
    check_close("ff vd", out.d, -40.0f, 1e-3f);
    check_close("ff vq", out.q, 120.0f, 1e-3f);

    /* Насыщение: выданный вектор на пределе, интеграторы не уехали. */
    foc_current_loop_t loop2 = loop;
    loop2.pi_d.integral = 0.0f;
    loop2.pi_q.integral = 0.0f;
    foc_dq_t sat = foc_current_step(&loop2, (foc_dq_t){0.0f, 500.0f},
                                    (foc_dq_t){0.0f, 0.0f},
                                    0.0f, 400.0f, 0.0001f);
    check_close("sat mag", sqrtf(sat.d * sat.d + sat.q * sat.q),
                400.0f / 1.7320508f, 0.01f);
    check_true("integral bounded",
               fabsf(loop2.pi_q.integral) < 400.0f);

    /* Оценки идентификации. */
    /* V=0.16*I+1.2: наклон 0.16 Ом линии, смещение не мешает. */
    check_close("rs line",
                foc_estimate_rs_line(1.2f + 0.16f * 5.0f, 5.0f,
                                     1.2f + 0.16f * 15.0f, 15.0f),
                0.16f, 1e-6f);
    /* L=(20-0.08*10)*0.0002/10=0.000384 Гн. */
    check_close("inductance",
                foc_estimate_inductance(20.0f, 0.08f, 10.0f, 0.0002f, 10.0f),
                0.000384f, 1e-9f);
    /* psi=120 В / 1000 рад/с=0.12 Вб. */
    check_close("flux", foc_estimate_flux(120.0f, 1000.0f), 0.12f, 1e-6f);
    check_true("rs degenerate nan",
               isnan(foc_estimate_rs_line(1.0f, 5.0f, 2.0f, 5.0f)));

    if (failures == 0) {
        printf("OK: all foc_math tests passed\n");
        return EXIT_SUCCESS;
    }
    printf("FAILURES: %d\n", failures);
    return EXIT_FAILURE;
}
