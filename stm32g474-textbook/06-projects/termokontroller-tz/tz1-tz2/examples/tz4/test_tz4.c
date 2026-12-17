#include "app.h"
#include <assert.h>
#include <stdio.h>

static pid_cfg_t base_pid(void)
{
    return (pid_cfg_t){
        .direction = PID_COOLING,
        .kp_x1000 = 50000, /* 50 промилле/градус */
        .ki_x1000 = 0,
        .kd_x1000 = 0,
        .setpoint_x10 = 550,
        .out_min_permille = 0,
        .out_max_permille = 1000,
        .output_bias_permille = 200,
        .d_alpha_q15 = 16384,
        .aw_gain_q15 = 16384,
        .anti_windup = PID_AW_BOTH,
        .max_dt_ms = 1000};
}

int main(void)
{
    pid_cfg_t cfg = base_pid();
    pid_t pid; pid_out_t po;
    pid_init(&pid);
    /* Охлаждение: PV=60, SP=55, P=5*50=250, bias=200 -> 450. */
    assert(pid_step(&pid, &cfg, 600, 100, &po) && po.output_permille == 450);
    assert(po.p_milli_permille == 250000);
    /* Нагрев: тот же PV выше SP выход убавляет. */
    cfg.direction = PID_HEATING;
    pid_init(&pid);
    assert(pid_step(&pid, &cfg, 600, 100, &po) && po.output_permille == 0);
    cfg.direction = PID_COOLING;

    /* Ki учитывает dt: 10 промилле/(град*с), ошибка 5 град.
       10 шагов по 100 мс дают тот же интеграл, что 1 шаг 1000 мс: 50. */
    cfg.kp_x1000 = 0; cfg.output_bias_permille = 0; cfg.ki_x1000 = 10000;
    pid_init(&pid);
    for (int i = 0; i < 10; i++)
        assert(pid_step(&pid, &cfg, 600, 100, &po));
    assert(po.i_milli_permille == 50000 && po.output_permille == 50);
    pid_t pid_one; pid_init(&pid_one);
    assert(pid_step(&pid_one, &cfg, 600, 1000, &po));
    assert(po.i_milli_permille == 50000 && po.output_permille == 50);
    /* Недостоверный dt состояние не меняет. */
    assert(!pid_step(&pid_one, &cfg, 700, 0, &po) && po.dt_error);
    assert(pid_one.integral_milli_permille == 50000);
    assert(!pid_step(&pid_one, &cfg, 700, 1001, &po) && po.dt_error);

    /* D по измерению: скачок SP производную не создаёт, рост PV создаёт.
       Kd=100 промилле/(град/с), alpha=0,5: PV +1 град за 100 мс = 10 град/с,
       фильтрованная производная 5 град/с, D=500 промилле. */
    cfg = base_pid();
    cfg.kp_x1000 = 0; cfg.output_bias_permille = 0; cfg.kd_x1000 = 100000;
    pid_init(&pid);
    assert(pid_step(&pid, &cfg, 550, 100, &po) && po.d_milli_permille == 0);
    cfg.setpoint_x10 = 500;
    assert(pid_step(&pid, &cfg, 550, 100, &po) && po.d_milli_permille == 0);
    assert(pid_step(&pid, &cfg, 560, 100, &po));
    assert(po.d_milli_permille == 500000 && po.output_permille == 500);

    /* Anti-windup: в насыщении интеграл не растёт дальше за предел. */
    cfg = base_pid();
    cfg.kp_x1000 = 0; cfg.output_bias_permille = 900; cfg.ki_x1000 = 100000;
    pid_init(&pid);
    for (int i = 0; i < 20; i++)
        assert(pid_step(&pid, &cfg, 650, 100, &po));
    assert(po.output_permille == 1000 && po.saturated == false);
    assert(po.i_milli_permille <= 100000);
    /* Ошибка сменила знак: выход уходит из насыщения без долгого хвоста. */
    assert(pid_step(&pid, &cfg, 450, 100, &po));
    assert(po.output_permille < 1000);

    /* Bumpless tracking: forced держал 300, возврат в auto начинается с 300. */
    cfg = base_pid();
    pid_init(&pid);
    assert(pid_track_output(&pid, &cfg, 600, 300, 100));
    assert(pid_step(&pid, &cfg, 600, 100, &po));
    assert(po.output_permille == 300);

    /* App: forced не маскирует FAULT и не отменяет защиту по максимуму. */
    app_cfg_t acfg = {
        .pid = base_pid(),
        .fan = {500, 700, 200, 300, 300, 1000, 250, 0},
        .hard_max_x10 = 750,
        .forced_permille = 200,
        .forced_duration_ms = 3000,
        .debounce_ms = 30,
        .button_active_high = true};
    app_t app; app_out_t ao;
    app_init(&app);
    tz3_out_t sensors = {0};
    sensors.control_valid = true;
    sensors.control_temp_x10 = 600;
    sensors.degraded = true;
    sensors.sensor_fault[0] = true;
    /* Дребезг: короткие фронты forced не переключают. */
    assert(!app_button_poll(&app, &acfg, false, 0));
    assert(!app_button_poll(&app, &acfg, true, 10));
    assert(!app_button_poll(&app, &acfg, false, 20));
    assert(!app_button_poll(&app, &acfg, true, 30));
    assert(!app_button_poll(&app, &acfg, true, 59));
    assert(app_button_poll(&app, &acfg, true, 60));
    assert(app.forced_active);
    assert(app_step(&app, &acfg, &sensors, 100, 100, &ao));
    assert(ao.mode == APP_MODE_FORCED && ao.target_permille == 200);
    assert(ao.fault && ao.degraded && ao.forced_active && !ao.protective);
    /* Горячая точка выше hard_max: защита главнее forced на 200. */
    sensors.control_temp_x10 = 800;
    assert(app_step(&app, &acfg, &sensors, 200, 100, &ao));
    assert(ao.mode == APP_MODE_PROTECTIVE && ao.protective);
    assert(ao.target_permille == 1000 && ao.duty_permille == 1000);
    assert(ao.fault && ao.forced_active); /* флаги не спрятаны режимом */
    /* Нет достоверного датчика: тоже protective, fault_both виден. */
    sensors.control_valid = false;
    sensors.protective_100 = true;
    sensors.fault_both = true;
    sensors.sensor_fault[1] = true;
    assert(app_step(&app, &acfg, &sensors, 300, 100, &ao));
    assert(ao.protective && ao.fault_both && ao.duty_permille == 1000);
    /* Forced заканчивается по времени сам. */
    sensors.control_valid = true;
    sensors.protective_100 = false;
    sensors.fault_both = false;
    sensors.control_temp_x10 = 600;
    assert(app_step(&app, &acfg, &sensors, 3060, 100, &ao));
    assert(!ao.forced_active && ao.mode == APP_MODE_AUTO);

    puts("tz4 pid/app tests: OK");
    return 0;
}
