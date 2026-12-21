/* Реализация rc_afsk.h. Чистый C + libm. */
#include "rc_afsk.h"
#include <string.h>
#include <math.h>

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

uint32_t rc_afsk_airtime_ms(uint32_t preamble_ms, size_t frame_len)
{
    uint32_t bits = preamble_ms * RC_AFSK_BAUD / 1000
                  + 16 + (uint32_t)frame_len * 8 + RC_AFSK_TAIL_BITS;
    return bits * 1000 / RC_AFSK_BAUD;
}

/* --- Модулятор --- */

void rc_afsk_tx_init(rc_afsk_tx_t *tx, const uint8_t *data, size_t len,
                     uint32_t preamble_ms, int16_t amplitude)
{
    memset(tx, 0, sizeof(*tx));
    tx->data = data;
    tx->len = len;
    tx->preamble_bits = preamble_ms * RC_AFSK_BAUD / 1000;
    tx->total_bits = tx->preamble_bits + 16 + (uint32_t)len * 8 + RC_AFSK_TAIL_BITS;
    tx->cur_bit = -1;
    tx->amplitude = amplitude;
}

int rc_afsk_tx_next_bit(rc_afsk_tx_t *tx)
{
    if (tx->bit_index >= tx->total_bits) return -1;
    uint32_t i = tx->bit_index++;
    if (i < tx->preamble_bits)
        return (i % 2 == 0) ? 1 : 0;                    /* 1010... */
    i -= tx->preamble_bits;
    if (i < 16)
        return (RC_AFSK_SYNC >> (15 - i)) & 1;           /* синхрослово, MSB первым */
    i -= 16;
    if (i < tx->len * 8)
        return (tx->data[i / 8] >> (7 - i % 8)) & 1;     /* кадр, MSB первым */
    i -= (uint32_t)tx->len * 8;
    return (i % 2 == 0) ? 1 : 0;                        /* хвост 1010... */
}

bool rc_afsk_tx_next_sample(rc_afsk_tx_t *tx, int16_t *out)
{
    if (tx->sample_in_bit == 0) {
        tx->cur_bit = rc_afsk_tx_next_bit(tx);
        if (tx->cur_bit < 0) return false;
    }
    float freq = tx->cur_bit ? RC_AFSK_MARK_HZ : RC_AFSK_SPACE_HZ;
    tx->phase += (float)(2.0 * M_PI * freq / RC_AFSK_SAMPLE_RATE);
    if (tx->phase > (float)(2.0 * M_PI)) tx->phase -= (float)(2.0 * M_PI);
    *out = (int16_t)(tx->amplitude * sinf(tx->phase));
    tx->sample_in_bit = (uint8_t)((tx->sample_in_bit + 1) % RC_AFSK_SAMPLES_PER_BIT);
    return true;
}

/* --- Демодулятор --- */

void rc_afsk_rx_init(rc_afsk_rx_t *rx, size_t expect_len)
{
    memset(rx, 0, sizeof(*rx));
    rx->expect_len = expect_len <= RC_AFSK_MAX_FRAME ? expect_len : RC_AFSK_MAX_FRAME;
    for (int k = 0; k < RC_AFSK_SAMPLES_PER_BIT; k++) {
        float am = (float)(2.0 * M_PI * RC_AFSK_MARK_HZ * k / RC_AFSK_SAMPLE_RATE);
        float as = (float)(2.0 * M_PI * RC_AFSK_SPACE_HZ * k / RC_AFSK_SAMPLE_RATE);
        rx->cos_mark[k] = cosf(am);  rx->sin_mark[k] = sinf(am);
        rx->cos_space[k] = cosf(as); rx->sin_space[k] = sinf(as);
    }
}

/* Энергии тонов по окну в один бит. Среднее вычитаем: звук с выхода
 * станции сидит на смещении АЦП, постоянная составляющая не должна
 * считаться тоном. */
static void tone_energies(rc_afsk_rx_t *rx, float *e_mark, float *e_space)
{
    float mean = 0;
    for (int k = 0; k < RC_AFSK_SAMPLES_PER_BIT; k++) mean += rx->window[k];
    mean /= RC_AFSK_SAMPLES_PER_BIT;
    float im = 0, qm = 0, is = 0, qs = 0;
    for (int k = 0; k < RC_AFSK_SAMPLES_PER_BIT; k++) {
        /* window кольцевой: k=0 — самый старый отсчёт окна */
        float x = rx->window[(rx->wpos + k) % RC_AFSK_SAMPLES_PER_BIT] - mean;
        im += x * rx->cos_mark[k];  qm += x * rx->sin_mark[k];
        is += x * rx->cos_space[k]; qs += x * rx->sin_space[k];
    }
    *e_mark = im * im + qm * qm;
    *e_space = is * is + qs * qs;
}

bool rc_afsk_rx_push(rc_afsk_rx_t *rx, int16_t sample,
                     uint8_t *out, size_t out_cap, size_t *out_len)
{
    rx->window[rx->wpos] = sample;
    rx->wpos = (uint8_t)((rx->wpos + 1) % RC_AFSK_SAMPLES_PER_BIT);
    uint32_t n = rx->sample_count++;
    if (n + 1 < RC_AFSK_SAMPLES_PER_BIT) return false;   /* окно ещё не полное */

    float e_mark, e_space;
    tone_energies(rx, &e_mark, &e_space);
    float amp = sqrtf(e_mark > e_space ? e_mark : e_space)
              / (RC_AFSK_SAMPLES_PER_BIT / 2);
    rx->level += (amp - rx->level) * 0.01f;             /* ~10 мс постоянная */

    int bit = (e_mark > e_space) ? 1 : 0;
    /* Решение относится к фазе n%8: окно кончилось на отсчёте n.
     * Только искатель этой фазы видит биты по одному на бит. */
    rc_afsk_hunter_t *h = &rx->hunter[n % RC_AFSK_SAMPLES_PER_BIT];

    if (!h->collecting) {
        h->shift = (uint16_t)((h->shift << 1) | bit);
        if (h->shift == RC_AFSK_SYNC) {
            h->collecting = true;
            h->byte_count = 0;
            h->bit_count = 0;
            h->cur_byte = 0;
            rx->sync_count++;
        }
        return false;
    }

    h->cur_byte = (uint8_t)((h->cur_byte << 1) | bit);
    if (++h->bit_count < 8) return false;
    h->bit_count = 0;
    h->bytes[h->byte_count++] = h->cur_byte;
    h->cur_byte = 0;
    if (h->byte_count < rx->expect_len) return false;

    h->collecting = false;
    h->shift = 0;
    if (!out || out_cap < rx->expect_len) return false;
    /* Окно соседней фазы на 1-3 отсчёта сдвинуто, но биты классифицирует
     * так же: тот же кадр собирается несколько раз подряд. Одинаковый
     * кадр в пределах 128 отсчётов — дубль, не выдаём. Другой кадр
     * (ложный захват перед настоящим) при этом не теряется. */
    if (rx->last_frame_valid &&
        n - rx->last_frame_sample < 128 &&
        memcmp(rx->last_frame, h->bytes, rx->expect_len) == 0)
        return false;
    memcpy(rx->last_frame, h->bytes, rx->expect_len);
    rx->last_frame_sample = n;
    rx->last_frame_valid = true;
    memcpy(out, h->bytes, rx->expect_len);
    if (out_len) *out_len = rx->expect_len;
    return true;
}
