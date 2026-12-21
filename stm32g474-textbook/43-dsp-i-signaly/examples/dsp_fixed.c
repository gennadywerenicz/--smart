/* dsp_fixed.c -- DSP-кирпичи в C как на МК (модуль 43, файлы 02/03/06):
 * Q15 FIR с аккумулятором int64 и насыщением, float-биквад RBJ,
 * детектор тона Гёрцеля. Чистый C11, на хосте сверяется с эталоном.
 * Проверка: gcc -std=c11 -Wall -Wextra -o /tmp/t43 dsp_fixed.c test_dsp_fixed.c -lm && /tmp/t43
 */
#include "dsp_fixed.h"
#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

int16_t q15_saturate(int32_t v)
{
    if (v > 32767)
        return 32767;
    if (v < -32768)
        return -32768;
    return (int16_t)v;
}

int16_t float_to_q15(float v)
{
    /* 1.0 в Q15 не представимо: насыщение, а не wrap (файл 03). */
    return q15_saturate((int32_t)lrintf(v * 32768.0f));
}

float q15_to_float(int16_t v)
{
    return (float)v / 32768.0f;
}

/* Q15 FIR, прямая форма с кольцевой историей вызывающего.
 * state -- массив num_taps, инициализируется нулями; state_idx
 * хранит вызывающий между вызовами (состояние фильтра между
 * блоками DMA сохраняется, файл 04). */
int16_t fir_q15(int16_t x, const int16_t *coef, int16_t *state,
                int num_taps, int *state_idx)
{
    state[*state_idx] = x;
    int64_t acc = 0; /* запас на рост суммы: файл 03 */
    int idx = *state_idx;
    for (int k = 0; k < num_taps; k++) {
        acc += (int64_t)coef[k] * state[idx];
        idx = (idx == 0) ? num_taps - 1 : idx - 1;
    }
    *state_idx = (*state_idx + 1) % num_taps;
    /* Q15*Q15 = Q30, сумма в Q30 -> сдвиг 15 с округлением. */
    int64_t y = (acc + (1 << 14)) >> 15;
    if (y > 32767)
        y = 32767;
    if (y < -32768)
        y = -32768;
    return (int16_t)y;
}

/* Коэффициенты биквада RBJ (lowpass/highpass/notch), a0 нормирован. */
void biquad_rbj(biquad_t *bq, biquad_kind_t kind, float f0, float fs, float q)
{
    float w0 = 2.0f * (float)M_PI * f0 / fs;
    float alpha = sinf(w0) / (2.0f * q);
    float cw = cosf(w0);
    float b0, b1, b2;
    switch (kind) {
    case BIQUAD_LOWPASS:
        b0 = (1.0f - cw) / 2.0f; b1 = 1.0f - cw; b2 = b0;
        break;
    case BIQUAD_HIGHPASS:
        b0 = (1.0f + cw) / 2.0f; b1 = -(1.0f + cw); b2 = b0;
        break;
    case BIQUAD_NOTCH:
    default:
        b0 = 1.0f; b1 = -2.0f * cw; b2 = 1.0f;
        break;
    }
    float a0 = 1.0f + alpha;
    bq->b0 = b0 / a0;
    bq->b1 = b1 / a0;
    bq->b2 = b2 / a0;
    bq->a1 = -2.0f * cw / a0;
    bq->a2 = (1.0f - alpha) / a0;
    bq->x1 = bq->x2 = bq->y1 = bq->y2 = 0.0f;
}

float biquad_process(biquad_t *bq, float x)
{
    float y = bq->b0 * x + bq->b1 * bq->x1 + bq->b2 * bq->x2
              - bq->a1 * bq->y1 - bq->a2 * bq->y2;
    bq->x2 = bq->x1;
    bq->x1 = x;
    bq->y2 = bq->y1;
    bq->y1 = y;
    return y;
}

/* Гёрцель: один тон, потоково. init -> process на каждый отсчёт ->
 * power в конце блока (квадрат амплитуды оценки, как в dsp.py). */
void goertzel_init(goertzel_t *g, float freq, float fs)
{
    g->coeff = 2.0f * cosf(2.0f * (float)M_PI * freq / fs);
    g->s1 = 0.0f;
    g->s2 = 0.0f;
    g->count = 0;
}

void goertzel_process(goertzel_t *g, float x)
{
    float s = x + g->coeff * g->s1 - g->s2;
    g->s2 = g->s1;
    g->s1 = s;
    g->count++;
}

float goertzel_power(const goertzel_t *g)
{
    if (g->count == 0)
        return 0.0f;
    float power = g->s1 * g->s1 + g->s2 * g->s2 - g->coeff * g->s1 * g->s2;
    float n = (float)g->count;
    return power * 4.0f / (n * n);
}
