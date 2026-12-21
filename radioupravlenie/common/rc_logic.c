/* Реализация rc_logic.h. Чистый C. */
#include "rc_logic.h"
#include <string.h>
#include <math.h>

void rc_failsafe_init(rc_failsafe_t *fs) { memset(fs, 0, sizeof(*fs)); }

void rc_failsafe_on_frame(rc_failsafe_t *fs, const rc_failsafe_cfg_t *cfg, uint32_t now_ms)
{
    fs->last_frame_ms = now_ms;
    if (fs->good_streak < 255) fs->good_streak++;
    if (fs->state == RC_LINK_OK) return;
    /* Возврат из HOLD/FAILSAFE/NO_SIGNAL только после серии кадров:
     * один случайный кадр на грани дальности не должен дёргать выходы. */
    if (fs->good_streak >= cfg->recover_frames) {
        fs->state = RC_LINK_OK;
        fs->ever_ok = true;
    }
}

enum rc_link_state rc_failsafe_tick(rc_failsafe_t *fs, const rc_failsafe_cfg_t *cfg, uint32_t now_ms)
{
    if (!fs->ever_ok && fs->state == RC_LINK_NO_SIGNAL) return fs->state;
    uint32_t age = now_ms - fs->last_frame_ms;   /* u32: переполнение не страшно */
    enum rc_link_state next;
    if (age <= cfg->hold_ms)          next = RC_LINK_OK;
    else if (age <= cfg->failsafe_ms) next = RC_LINK_HOLD;
    else                              next = RC_LINK_FAILSAFE;
    if (next != RC_LINK_OK) fs->good_streak = 0;
    if (next == RC_LINK_FAILSAFE && fs->state != RC_LINK_FAILSAFE)
        fs->failsafe_count++;
    /* Из FAILSAFE/HOLD назад в OK только через on_frame (серия кадров),
     * а не по таймеру. */
    if (!(next == RC_LINK_OK && fs->state != RC_LINK_OK))
        fs->state = next;
    return fs->state;
}

void rc_dedup_init(rc_dedup_t *d) { memset(d, 0, sizeof(*d)); }

bool rc_dedup_seen(rc_dedup_t *d, const rc_frame_t *f)
{
    for (int i = 0; i < RC_DEDUP_SIZE; i++) {
        if (d->e[i].used && d->e[i].pair == f->pair_id && d->e[i].src == f->src &&
            d->e[i].type == f->type && d->e[i].seq == f->seq)
            return true;
    }
    d->e[d->head].pair = f->pair_id; d->e[d->head].src = f->src;
    d->e[d->head].type = f->type;    d->e[d->head].seq = f->seq;
    d->e[d->head].used = true;
    d->head = (uint8_t)((d->head + 1) % RC_DEDUP_SIZE);
    return false;
}

bool rc_seq_newer(uint16_t a, uint16_t b) { return (int16_t)(a - b) > 0; }

void rc_duty_init(rc_duty_t *d, uint32_t window_ms, uint16_t duty_permille, uint32_t now_ms)
{
    d->window_ms = window_ms;
    d->duty_permille = duty_permille;
    d->budget_ms = (int32_t)((uint64_t)window_ms * duty_permille / 1000);
    d->last_ms = now_ms;
}

bool rc_duty_allow(rc_duty_t *d, uint32_t airtime_ms, uint32_t now_ms)
{
    int32_t cap = (int32_t)((uint64_t)d->window_ms * d->duty_permille / 1000);
    uint32_t dt = now_ms - d->last_ms;
    d->last_ms = now_ms;
    /* Пополнение: duty_permille мс бюджета на каждую секунду... точнее:
     * на dt мс времени начисляется dt*duty/1000 мс эфира. */
    d->budget_ms += (int32_t)((uint64_t)dt * d->duty_permille / 1000);
    if (d->budget_ms > cap) d->budget_ms = cap;
    if ((int32_t)airtime_ms > d->budget_ms) return false;
    d->budget_ms -= (int32_t)airtime_ms;
    return true;
}

uint32_t rc_lora_airtime_ms(uint32_t bw_hz, uint8_t sf, uint8_t cr, uint8_t payload_len)
{
    if (bw_hz == 0 || sf < 6 || sf > 12 || cr < 1 || cr > 4) return 0;
    double tsym_ms = (double)(1u << sf) / (double)bw_hz * 1000.0;
    int de = (tsym_ms > 16.0) ? 1 : 0;               /* low data rate optimize */
    double num = 8.0 * payload_len - 4.0 * sf + 28.0 + 16.0;  /* CRC on, header on */
    double den = 4.0 * (sf - 2 * de);
    double payload_syms = 8.0 + ceil(num / den) * (cr + 4);
    if (payload_syms < 8.0) payload_syms = 8.0;
    double total_ms = (8.0 + 4.25 + payload_syms) * tsym_ms;  /* preamble 8 */
    return (uint32_t)(total_ms + 0.5);
}

uint16_t rc_stick_map(const rc_stick_cfg_t *cfg, uint16_t adc_raw)
{
    /* Нормируем в -1000..+1000 относительно центра, обе половины отдельно:
     * калибровка min/center/max не обязана быть симметричной. */
    int32_t x;
    if (adc_raw >= cfg->adc_center) {
        int32_t span = (int32_t)cfg->adc_max - cfg->adc_center;
        x = span > 0 ? (int32_t)(adc_raw - cfg->adc_center) * 1000 / span : 0;
    } else {
        int32_t span = (int32_t)cfg->adc_center - cfg->adc_min;
        x = span > 0 ? -(int32_t)(cfg->adc_center - adc_raw) * 1000 / span : 0;
    }
    if (x > 1000) x = 1000;
    if (x < -1000) x = -1000;
    int32_t db = cfg->deadband_pct * 10;             /* % -> промилле хода */
    if (x > -db && x < db) x = 0;
    else if (db > 0 && db < 1000) {                  /* растянуть остаток хода */
        x = x > 0 ? (x - db) * 1000 / (1000 - db)
                  : (x + db) * 1000 / (1000 - db);
    }
    if (cfg->expo_pct > 0) {                         /* y = (1-e)x + e*x^3/1e6 */
        int32_t e = cfg->expo_pct;
        int64_t cube = (int64_t)x * x * x / 1000000;
        x = (int32_t)(((100 - e) * (int64_t)x + e * cube) / 100);
    }
    if (cfg->invert) x = -x;
    return (uint16_t)(RC_CH_NEUTRAL + x / 2);        /* +-1000 -> 1000..2000 */
}
