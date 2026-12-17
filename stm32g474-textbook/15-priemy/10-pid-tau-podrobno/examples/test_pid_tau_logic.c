#include "pid_tau_logic.h"

#include <math.h>
#include <stdio.h>
#include <stdlib.h>

static void check(bool cond, const char *msg) {
    if (!cond) {
        fprintf(stderr, "FAIL: %s\n", msg);
        exit(1);
    }
}

static bool near(float a, float b, float eps) { return fabsf(a - b) <= eps; }

static pid_controller_cfg_t base_cfg(void) {
    pid_controller_cfg_t cfg = {0};
    cfg.gains.kp = 10.0f;
    cfg.gains.ki = 1.0f;
    cfg.gains.kd = 0.0f;
    cfg.out_min = 0.0f;
    cfg.out_max = 100.0f;
    cfg.bias = 0.0f;
    cfg.setpoint_weight_b = 1.0f;
    cfg.derivative_weight_c = 0.0f;
    cfg.derivative_filter_tau_s = 0.0f;
    cfg.tracking_time_s = 1.0f;
    cfg.integral_min = -1000.0f;
    cfg.integral_max = 1000.0f;
    cfg.error_deadband = 0.0f;
    cfg.freeze_integral_in_deadband = false;
    cfg.anti_windup = PID_AW_BACK_CALCULATION;
    return cfg;
}

int main(void) {
    /* Формы PID: ISA <-> parallel <-> series туда-обратно. */
    pid_isa_t isa = {2.0f, 10.0f, 1.0f};
    pid_parallel_t par;
    check(pid_isa_to_parallel(&isa, &par), "isa->parallel");
    check(near(par.kp, 2.0f, 1e-6f) && near(par.ki, 0.2f, 1e-6f) &&
          near(par.kd, 2.0f, 1e-6f), "isa values");
    pid_isa_t isa2;
    check(pid_parallel_to_isa(&par, &isa2), "parallel->isa");
    check(near(isa2.ti_s, 10.0f, 1e-5f) && near(isa2.td_s, 1.0f, 1e-5f),
          "isa roundtrip");
    pid_series_t series;
    check(pid_parallel_to_series(&par, &series), "parallel->series");
    pid_parallel_t par2;
    check(pid_series_to_parallel(&series, &par2), "series->parallel");
    check(near(par2.kp, par.kp, 1e-4f) && near(par2.ki, par.ki, 1e-5f) &&
          near(par2.kd, par.kd, 1e-4f), "series roundtrip");
    /* Ti < 4*Td: вещественной series-формы нет. */
    pid_parallel_t no_series = {1.0f, 1.0f, 1.0f}; /* Ti=1, Td=1 */
    check(!pid_parallel_to_series(&no_series, &series), "series impossible");

    /* Anti-windup: долгое насыщение не накручивает интеграл в космос. */
    pid_controller_cfg_t cfg = base_cfg();
    pid_controller_t pid;
    float out = 0.0f;
    pid_controller_init(&pid);
    for (int i = 0; i < 1000; i++)
        check(pid_controller_step(&pid, &cfg, 100.0f, 0.0f, 0.1f, &out),
              "pid saturated step");
    check(near(out, 100.0f, 1e-4f), "pid saturated output");
    check(pid.integral_out < 200.0f, "back-calculation limits integral");
    /* Ошибка исчезла: выход не должен висеть в насыщении из-за windup. */
    check(pid_controller_step(&pid, &cfg, 50.0f, 50.0f, 0.1f, &out), "pid settle");
    check(out < 100.0f, "no windup hangover");

    /* Conditional integration при обратном действии. */
    cfg = base_cfg();
    cfg.gains.kp = -10.0f;
    cfg.gains.ki = -1.0f;
    cfg.anti_windup = PID_AW_CONDITIONAL;
    pid_controller_init(&pid);
    for (int i = 0; i < 100; i++)
        pid_controller_step(&pid, &cfg, 0.0f, 100.0f, 0.1f, &out);
    check(pid.integral_out > -200.0f, "conditional aw reverse action");

    /* Derivative on measurement: скачок SP при c=0 не даёт D-пика,
     * при c=1 даёт. b=0 убирает и P-скачок. */
    cfg = base_cfg();
    cfg.gains.kp = 0.0f;
    cfg.gains.ki = 0.0f;
    cfg.gains.kd = 10.0f;
    cfg.setpoint_weight_b = 0.0f;
    cfg.derivative_weight_c = 0.0f;
    cfg.out_min = -1000.0f;
    cfg.out_max = 1000.0f;
    pid_controller_init(&pid);
    pid_controller_step(&pid, &cfg, 50.0f, 50.0f, 0.1f, &out);
    pid_controller_step(&pid, &cfg, 60.0f, 50.0f, 0.1f, &out);
    check(near(out, 0.0f, 1e-4f), "no derivative kick c=0");
    cfg.derivative_weight_c = 1.0f;
    pid_controller_init(&pid);
    pid_controller_step(&pid, &cfg, 50.0f, 50.0f, 0.1f, &out);
    pid_controller_step(&pid, &cfg, 60.0f, 50.0f, 0.1f, &out);
    check(out > 100.0f, "derivative kick c=1");

    /* D-фильтр: тот же скачок PV даёт меньший пик, чем без фильтра. */
    cfg.derivative_weight_c = 0.0f;
    pid_controller_init(&pid);
    pid_controller_step(&pid, &cfg, 50.0f, 50.0f, 0.1f, &out);
    pid_controller_step(&pid, &cfg, 50.0f, 51.0f, 0.1f, &out);
    float d_unfiltered = out;
    cfg.derivative_filter_tau_s = 0.5f;
    pid_controller_init(&pid);
    pid_controller_step(&pid, &cfg, 50.0f, 50.0f, 0.1f, &out);
    pid_controller_step(&pid, &cfg, 50.0f, 51.0f, 0.1f, &out);
    check(fabsf(out) < fabsf(d_unfiltered), "derivative filter softens");

    /* Мёртвая зона непрерывна, рампа идёт с заданной скоростью. */
    check(near(pid_error_deadband(0.4f, 0.5f), 0.0f, 1e-6f), "deadband in");
    check(near(pid_error_deadband(1.5f, 0.5f), 1.0f, 1e-6f), "deadband out");
    check(near(pid_error_deadband(-1.5f, 0.5f), -1.0f, 1e-6f), "deadband neg");
    setpoint_ramp_t ramp;
    setpoint_ramp_init(&ramp, 20.0f);
    setpoint_ramp_step(&ramp, 60.0f, 2.0f, 1.0f, 1.0f, &out);
    check(near(out, 22.0f, 1e-6f), "ramp up");
    setpoint_ramp_step(&ramp, 0.0f, 2.0f, 1.0f, 1.0f, &out);
    check(near(out, 21.0f, 1e-6f), "ramp down slower");

    /* Bumpless: выход в момент включения равен фактическому. */
    cfg = base_cfg();
    pid_controller_init(&pid);
    check(pid_controller_bumpless(&pid, &cfg, 55.0f, 50.0f, 43.0f),
          "bumpless init");
    pid_controller_step(&pid, &cfg, 55.0f, 50.0f, 0.001f, &out);
    check(near(out, 43.0f, 0.1f), "bumpless output");

    /* FOPDT с задержкой: до конца L PV не двигается, потом растёт к цели. */
    fopdt_delay_model_t model;
    check(fopdt_delay_init(&model, 20.0f, 0.08f, 60.0f, 5, 20.0f, 0.0f),
          "fopdt init");
    float pv = 0.0f;
    for (int i = 0; i < 5; i++) fopdt_delay_step(&model, 500.0f, 1.0f, &pv);
    check(near(pv, 20.0f, 1e-4f), "dead time holds pv");
    for (int i = 0; i < 600; i++) fopdt_delay_step(&model, 500.0f, 1.0f, &pv);
    check(near(pv, 60.0f, 0.1f), "fopdt settles ambient+K*u");

    /* Идентификация по синтетическому логу известной модели. */
    step_sample_t samples[241];
    fopdt_delay_init(&model, 20.0f, 0.08f, 60.0f, 5, 20.0f, 0.0f);
    samples[0].t_s = 0.0f;
    samples[0].pv = 20.0f;
    for (int i = 1; i < 241; i++) {
        fopdt_delay_step(&model, 500.0f, 1.0f, &pv);
        samples[i].t_s = (float)i;
        samples[i].pv = pv;
    }
    fopdt_estimate_t est;
    check(fopdt_estimate_step(samples, 241, 0.0f, 500.0f, 20.0f, 60.0f,
                              0.05f, &est), "fopdt estimate");
    check(near(est.gain, 0.08f, 1e-5f), "estimate K");
    check(est.dead_time_s > 3.0f && est.dead_time_s < 8.0f, "estimate L");
    check(est.tau_s > 45.0f && est.tau_s < 75.0f, "estimate tau");
    check(!est.uncertain, "estimate certain");

    /* Smith: предсказание опережает задержанный замер на той же модели. */
    smith_predictor_t smith;
    check(smith_predictor_init(&smith, 20.0f, 0.08f, 60.0f, 5, 20.0f),
          "smith init");
    fopdt_delay_init(&model, 20.0f, 0.08f, 60.0f, 5, 20.0f, 0.0f);
    float predicted = 0.0f;
    for (int i = 0; i < 30; i++) {
        fopdt_delay_step(&model, 500.0f, 1.0f, &pv);
        smith_predictor_predict(&smith, pv, &predicted);
        smith_predictor_update(&smith, 500.0f, 1.0f);
    }
    check(predicted > pv + 1.0f, "smith predicts ahead");
    float model_err = 0.0f;
    smith_predictor_model_error(&smith, pv, &model_err);
    check(fabsf(model_err) < 1.0f, "smith model tracks plant");

    /* Feedforward статический и lead-lag. */
    check(feedforward_static(55.0f, 20.0f, 0.08f, 0.0f, 1000.0f, &out),
          "ff static");
    check(near(out, 437.5f, 0.01f), "ff value");
    feedforward_leadlag_cfg_t ffcfg = {2.0f, 5.0f, 1.0f, -1000.0f, 1000.0f};
    feedforward_leadlag_t ff;
    feedforward_leadlag_init(&ff);
    feedforward_leadlag_step(&ff, &ffcfg, 0.0f, 0.1f, &out);
    feedforward_leadlag_step(&ff, &ffcfg, 10.0f, 0.1f, &out);
    check(out > 20.0f, "lead-lag anticipates");
    for (int i = 0; i < 200; i++)
        feedforward_leadlag_step(&ff, &ffcfg, 10.0f, 0.1f, &out);
    check(near(out, 20.0f, 0.1f), "lead-lag settles to gain");

    /* Gain scheduling: интерполяция и края без экстраполяции. */
    gain_schedule_point_t table[3] = {
        {0.0f, {10.0f, 1.0f, 0.0f}},
        {50.0f, {20.0f, 2.0f, 5.0f}},
        {100.0f, {40.0f, 4.0f, 10.0f}},
    };
    pid_parallel_t g;
    check(gain_schedule_lookup(table, 3, 25.0f, &g), "schedule lookup");
    check(near(g.kp, 15.0f, 1e-5f) && near(g.kd, 2.5f, 1e-5f),
          "schedule interp");
    gain_schedule_lookup(table, 3, 500.0f, &g);
    check(near(g.kp, 40.0f, 1e-5f), "schedule clamps high");

    /* Каскад: внешний задаёт внутреннему, выход в границах. */
    cascade_cfg_t ccfg;
    ccfg.outer_cfg = base_cfg();
    ccfg.outer_cfg.gains.kp = 5.0f;
    ccfg.outer_cfg.gains.ki = 0.1f;
    ccfg.inner_cfg = base_cfg();
    ccfg.inner_cfg.gains.kp = 2.0f;
    ccfg.inner_cfg.gains.ki = 0.5f;
    ccfg.inner_setpoint_min = 0.0f;
    ccfg.inner_setpoint_max = 80.0f;
    cascade_t cascade;
    cascade_init(&cascade);
    for (int i = 0; i < 50; i++)
        check(cascade_step(&cascade, &ccfg, 55.0f, 40.0f, 30.0f, 0.1f, &out),
              "cascade step");
    check(cascade.inner_setpoint <= 80.0f && out >= 0.0f && out <= 100.0f,
          "cascade limits");

    /* Split-range: мёртвая зона и только один канал. */
    float cha = 0.0f, chb = 0.0f;
    split_range_map(30.0f, 5.0f, 100.0f, &cha, &chb);
    check(near(cha, 25.0f, 1e-5f) && near(chb, 0.0f, 1e-5f), "split A");
    split_range_map(-30.0f, 5.0f, 100.0f, &cha, &chb);
    check(near(cha, 0.0f, 1e-5f) && near(chb, 25.0f, 1e-5f), "split B");
    split_range_map(3.0f, 5.0f, 100.0f, &cha, &chb);
    check(cha == 0.0f && chb == 0.0f, "split deadband");

    /* Фильтры: медиана режет выброс, Kalman сглаживает шум. */
    float v5[5] = {10.0f, 10.1f, 99.0f, 9.9f, 10.0f};
    check(median_filter_5(v5, &out) && near(out, 10.0f, 0.01f), "median5");
    kalman_scalar_t kal;
    kalman_scalar_init(&kal);
    kalman_scalar_step(&kal, 50.0f, 0.001f, 0.25f, &out);
    for (int i = 0; i < 50; i++)
        kalman_scalar_step(&kal, (i % 2) ? 50.5f : 49.5f, 0.001f, 0.25f, &out);
    check(fabsf(out - 50.0f) < 0.2f, "kalman smooths");

    /* Autotune: ZN агрессивнее TL; SIMC по модели. */
    pid_parallel_t zn, tl;
    float ku = 0.0f;
    check(autotune_relay_gains(250.0f, 2.0f, 40.0f,
                               AUTOTUNE_RULE_ZIEGLER_NICHOLS, &zn, &ku),
          "relay zn");
    check(near(ku, 159.15f, 0.1f), "ku value");
    check(autotune_relay_gains(250.0f, 2.0f, 40.0f,
                               AUTOTUNE_RULE_TYREUS_LUYBEN, &tl, NULL),
          "relay tl");
    check(tl.kp < zn.kp && tl.ki < zn.ki, "tl softer than zn");
    pid_parallel_t simc;
    check(autotune_simc_pi(0.08f, 60.0f, 5.0f, 0.0f, &simc), "simc");
    check(near(simc.kp, 75.0f, 0.1f), "simc kp"); /* 12.5*60/10 */
    check(simc.kd == 0.0f, "simc is PI");

    /* Запасы: мягкий PI устойчив с запасом, жёсткий теряет фазу. */
    pid_isa_t soft = {30.0f, 60.0f, 0.0f};
    stability_margins_t margins;
    check(stability_margins_fopdt_pid(0.08f, 60.0f, 5.0f, &soft, 10.0f,
                                      &margins), "margins soft");
    check(margins.have_gain_crossover && margins.phase_margin_deg > 30.0f,
          "soft phase margin");
    pid_isa_t hard = {300.0f, 20.0f, 0.0f};
    check(stability_margins_fopdt_pid(0.08f, 60.0f, 5.0f, &hard, 10.0f,
                                      &margins), "margins hard");
    check(margins.phase_margin_deg < 30.0f, "hard loses margin");

    /* Метрики лога: перелёт, установление, насыщение, колебания. */
    step_sample_t log_s[6] = {{0, 20}, {1, 40}, {2, 57}, {3, 54},
                              {4, 55.2f}, {5, 55.0f}};
    float outputs[6] = {100, 100, 50, 40, 43, 43};
    log_metrics_t metrics;
    check(log_metrics_compute(log_s, 6, 55.0f, 0.5f, outputs, 0.0f, 100.0f,
                              1, &metrics), "metrics");
    check(near(metrics.overshoot, 2.0f, 1e-5f), "metrics overshoot");
    check(near(metrics.settling_time_s, 4.0f, 1e-5f), "metrics settling");
    check(near(metrics.saturation_fraction, 2.0f / 6.0f, 1e-5f),
          "metrics saturation");
    check(metrics.error_zero_crossings == 3, "metrics crossings");
    check(metrics.iae > 0.0f && metrics.ise > 0.0f, "metrics integrals");

    printf("pid_tau_logic tests OK\n");
    return 0;
}
