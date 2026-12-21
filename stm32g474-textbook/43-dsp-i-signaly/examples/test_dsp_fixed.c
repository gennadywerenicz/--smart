/* test_dsp_fixed.c -- хост-тест DSP-кирпичей модуля 43. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <string.h>
#include "dsp_fixed.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

static float sine_at(float freq, float fs, int i)
{
    return sinf(2.0f * (float)M_PI * freq * (float)i / fs);
}

static float rms_tail(const float *x, int n, int skip)
{
    double acc = 0;
    for (int i = skip; i < n; i++)
        acc += (double)x[i] * x[i];
    return (float)sqrt(acc / (n - skip));
}

int main(void)
{
    /* Q15 преобразования и насыщение. */
    assert(float_to_q15(0.5f) == 16384);
    assert(float_to_q15(1.0f) == 32767);
    assert(float_to_q15(-1.0f) == -32768);
    assert(fabsf(q15_to_float(16384) - 0.5f) < 1e-6f);

    /* Q15 FIR скользящего среднего на 4: ступенька 0.8 -> выход 0.8,
     * полная шкала не переполняется wrap-ом. */
    int16_t coef[4] = {8192, 8192, 8192, 8192}; /* 0.25 каждый */
    int16_t state[4] = {0, 0, 0, 0};
    int idx = 0;
    int16_t y = 0;
    for (int i = 0; i < 16; i++)
        y = fir_q15(float_to_q15(0.8f), coef, state, 4, &idx);
    assert(fabsf(q15_to_float(y) - 0.8f) < 0.001f);
    memset(state, 0, sizeof state);
    idx = 0;
    for (int i = 0; i < 16; i++)
        y = fir_q15(32767, coef, state, 4, &idx);
    assert(y > 32000); /* насыщение/полная шкала, не отрицательный wrap */

    /* Биквад ФНЧ 1 кГц при fs=10 кГц: 100 Гц проходит, 4 кГц подавлен. */
    float out[2000];
    biquad_t bq;
    biquad_rbj(&bq, BIQUAD_LOWPASS, 1000.0f, 10000.0f, 0.7071f);
    for (int i = 0; i < 2000; i++)
        out[i] = biquad_process(&bq, sine_at(100.0f, 10000.0f, i));
    assert(rms_tail(out, 2000, 500) > 0.68f);
    biquad_rbj(&bq, BIQUAD_LOWPASS, 1000.0f, 10000.0f, 0.7071f);
    for (int i = 0; i < 2000; i++)
        out[i] = biquad_process(&bq, sine_at(4000.0f, 10000.0f, i));
    assert(rms_tail(out, 2000, 500) < 0.05f);

    /* Гёрцель: тон 50 Гц амплитуды 1,0 при fs=1000, блок 1000. */
    goertzel_t g;
    goertzel_init(&g, 50.0f, 1000.0f);
    for (int i = 0; i < 1000; i++)
        goertzel_process(&g, sine_at(50.0f, 1000.0f, i));
    assert(fabsf(goertzel_power(&g) - 1.0f) < 0.05f);
    goertzel_init(&g, 60.0f, 1000.0f);
    for (int i = 0; i < 1000; i++)
        goertzel_process(&g, sine_at(50.0f, 1000.0f, i));
    assert(goertzel_power(&g) < 0.05f);

    printf("test_dsp_fixed OK\n");
    return 0;
}
