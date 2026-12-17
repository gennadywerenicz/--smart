#include "autotune.h"
#include "pid_advanced.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>

/* Модель: ambient 20 C, K=0,08 C/промилле, tau=60 c, задержка 5 c.
   Выход 500 промилле даёт установившиеся 60 C. */
int main(void)
{
    autotune_cfg_t cfg = {550, 5, 700, 300, 400, 700, 600000, 3};
    autotune_t at;
    assert(autotune_start(&at, &cfg, 0));
    float temp = 55.0f;
    float delay_line[50];
    for (int i = 0; i < 50; i++) delay_line[i] = 437.5f; /* держит 55 C */
    int di = 0;
    uint32_t now = 0;
    while (at.state == AUTOTUNE_RUNNING && now < 600000) {
        int16_t pv = (int16_t)lrintf(temp * 10.0f);
        uint16_t out = autotune_step(&at, pv, now);
        float delayed = delay_line[di];
        delay_line[di] = (float)out;
        di = (di + 1) % 50;
        float target = 20.0f + 0.08f * delayed;
        temp += (target - temp) * (1.0f - expf(-0.1f / 60.0f));
        now += 100;
    }
    assert(at.state == AUTOTUNE_DONE);
    assert(at.tu_s > 10.0f && at.tu_s < 300.0f);
    assert(at.ku_permille_per_deg > 0.0f);
    assert(at.amplitude_deg > 0.5f);
    pid_gains_t soft, zn;
    assert(autotune_suggest_pid(&at, true, &soft));
    assert(autotune_suggest_pid(&at, false, &zn));
    assert(soft.kp < zn.kp); /* TL мягче ZN */
    printf("autotune model: Tu=%.1fs Ku=%.1f amp=%.2fC Kp soft=%.1f zn=%.1f\n",
           (double)at.tu_s, (double)at.ku_permille_per_deg,
           (double)at.amplitude_deg, (double)soft.kp, (double)zn.kp);

    /* Лимит температуры и отмена останавливают опыт. */
    assert(autotune_start(&at, &cfg, 0));
    (void)autotune_step(&at, 701, 100);
    assert(at.state == AUTOTUNE_ABORTED_LIMIT);
    assert(autotune_start(&at, &cfg, 0));
    autotune_cancel(&at);
    assert(at.state == AUTOTUNE_CANCELLED);

    /* FOPDT step: скачок в t=10 c, K=0,08, tau=30 c, задержка 5 c. */
    fopdt_sample_t samples[201];
    for (int i = 0; i <= 200; i++) {
        float t = (float)i;
        float y = 20.0f;
        if (t > 15.0f)
            y = 20.0f + 40.0f * (1.0f - expf(-(t - 15.0f) / 30.0f));
        samples[i].t_ms = (uint32_t)i * 1000u;
        samples[i].pv_x10 = (int16_t)lrintf(y * 10.0f);
    }
    fopdt_t f;
    assert(fopdt_estimate(samples, 201, 10000, 500, 200, 600, &f));
    assert(fabsf(f.gain_deg_per_permille - 0.08f) < 0.001f);
    assert(f.dead_time_s > 4.0f && f.dead_time_s < 7.0f);
    assert(f.tau_s > 25.0f && f.tau_s < 36.0f);
    assert(!f.uncertain);
    printf("fopdt model: K=%.3f L=%.1fs tau=%.1fs\n",
           (double)f.gain_deg_per_permille, (double)f.dead_time_s,
           (double)f.tau_s);
    /* Учебная модель, не измеренный объект: ambient=20, K=0,08, tau=60.
       u=437,5 промилле держит 55 C именно из-за ambient offset. */
    fopdt_model_t model;
    assert(fopdt_model_init(&model, 20.0f, 0.08f, 60.0f, 55.0f));
    for (int i = 0; i < 100; i++) assert(fopdt_model_step(&model, 437.5f, 1.0f));
    assert(fabsf(model.temp_deg - 55.0f) < 0.01f);
    float u_ff = 0.0f;
    assert(feedforward_permille(55.0f, 20.0f, 0.08f, 0.0f, 1000.0f, &u_ff));
    assert(fabsf(u_ff - 437.5f) < 0.01f);

    /* Smith: буфер инициализирован начальной температурой, скачка нет;
       после шага быстрая модель уходит раньше задержанной. */
    smith_t smith;
    float predicted = 0.0f;
    assert(smith_init(&smith, 20.0f, 0.08f, 60.0f, 5, 55.0f));
    assert(smith_predict(&smith, 55.0f, &predicted));
    assert(fabsf(predicted - 55.0f) < 0.001f);
    for (int i = 0; i < 5; i++) assert(smith_update(&smith, 700.0f, 1.0f));
    assert(smith.model.temp_deg > smith.delayed_deg);
    assert(smith_predict(&smith, 55.0f, &predicted));
    assert(predicted > 55.0f);

    /* Kalman: первый замер инициализирует, дальше оценка скорости
       ловит линейный рост 0,1 C/с при шуме +-0,2 C. */
    kalman_temp_t kal;
    assert(kalman_temp_init(&kal, 0.0001f, 0.00001f, 0.04f));
    for (int i = 0; i < 200; i++) {
        float z = 50.0f + 0.01f * (float)i + ((i % 2) ? 0.2f : -0.2f);
        assert(kalman_temp_step(&kal, z, 0.1f));
    }
    assert(fabsf(kal.temp_deg - 51.99f) < 0.3f);
    assert(kal.rate_deg_s > 0.03f && kal.rate_deg_s < 0.2f);
    printf("pid_advanced model: u_ff=%.1f smith_pred=%.2f kalman=%.2f rate=%.3f\n",
           (double)u_ff, (double)predicted, (double)kal.temp_deg,
           (double)kal.rate_deg_s);
    printf("tz10 tests OK\n");
    return 0;
}
