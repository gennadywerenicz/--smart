/* dsp_fixed.h -- объявления DSP-кирпичей модуля 43. */
#ifndef DSP_FIXED_H
#define DSP_FIXED_H

#include <stdint.h>

int16_t q15_saturate(int32_t v);
int16_t float_to_q15(float v);
float q15_to_float(int16_t v);

int16_t fir_q15(int16_t x, const int16_t *coef, int16_t *state,
                int num_taps, int *state_idx);

typedef enum {
    BIQUAD_LOWPASS = 0,
    BIQUAD_HIGHPASS,
    BIQUAD_NOTCH
} biquad_kind_t;

typedef struct {
    float b0, b1, b2, a1, a2;
    float x1, x2, y1, y2;
} biquad_t;

void biquad_rbj(biquad_t *bq, biquad_kind_t kind, float f0, float fs, float q);
float biquad_process(biquad_t *bq, float x);

typedef struct {
    float coeff;
    float s1, s2;
    int count;
} goertzel_t;

void goertzel_init(goertzel_t *g, float freq, float fs);
void goertzel_process(goertzel_t *g, float x);
float goertzel_power(const goertzel_t *g);

#endif
