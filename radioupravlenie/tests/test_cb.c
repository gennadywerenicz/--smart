/* Хост-тесты CB-моста: короткий кадр, AFSK-модем loopback-ом,
 * профиль failsafe для CB. Железа и эфира не надо: gcc.
 * Запуск: make -C tests && ./tests/test_cb */
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include <math.h>
#include "../common/rc_cb.h"
#include "../common/rc_afsk.h"
#include "../common/rc_logic.h"
#include "../common/rc_config.h"

static int passed;
#define CHECK(x) do { assert(x); passed++; } while (0)

/* Детерминированный шум: тест не должен зависеть от rand() системы. */
static uint32_t rng_state = 12345;
static int noise(int amp)
{
    rng_state = rng_state * 1103515245u + 12345u;
    return (int)((rng_state >> 16) % (uint32_t)(2 * amp + 1)) - amp;
}

/* Прогнать кадр через модулятор -> канал -> демодулятор.
 * mode: 0 чистый синус, 1 тихий + смещение + шум, 2 шум сильнее,
 *       3 квадратный тон LEDC через однополюсный RC (как в прошивке).
 * Возвращает число выданных демодулятором кадров. */
static int loopback(const uint8_t *frame, int mode, int lead_samples,
                    uint8_t *out, size_t *out_len)
{
    rc_afsk_rx_t rx;
    rc_afsk_rx_init(&rx, RC_CB_FRAME_SIZE);
    int got = 0;
    for (int i = 0; i < lead_samples; i++)
        if (rc_afsk_rx_push(&rx, (int16_t)noise(300), out, 32, out_len)) got++;

    rc_afsk_tx_t tx;
    rc_afsk_tx_init(&tx, frame, RC_CB_FRAME_SIZE, RC_CB_PREAMBLE_MS, 12000);
    if (mode < 3) {
        int16_t s;
        while (rc_afsk_tx_next_sample(&tx, &s)) {
            int v = s;
            if (mode == 1) v = v / 3 + 800 + noise(900);   /* тихо, смещение, шум */
            if (mode == 2) v = v / 2 + noise(2500);        /* шум заметный */
            if (rc_afsk_rx_push(&rx, (int16_t)v, out, 32, out_len)) got++;
        }
    } else {
        float y = 0, phase = 0;
        int bit;
        while ((bit = rc_afsk_tx_next_bit(&tx)) >= 0) {
            float f = bit ? RC_AFSK_MARK_HZ : RC_AFSK_SPACE_HZ;
            for (int k = 0; k < RC_AFSK_SAMPLES_PER_BIT; k++) {
                phase += (float)(2 * M_PI * f / RC_AFSK_SAMPLE_RATE);
                if (phase > 2 * M_PI) phase -= (float)(2 * M_PI);
                float sq = sinf(phase) >= 0 ? 9000.0f : -9000.0f;
                y += (sq - y) * 0.35f;                     /* RC-фильтр грубо */
                if (rc_afsk_rx_push(&rx, (int16_t)(y + noise(500)),
                                    out, 32, out_len)) got++;
            }
        }
    }
    return got;
}

int main(void)
{
    /* Короткий кадр: roundtrip и битый CRC */
    rc_cb_frame_t cb = { RC_CB_CONTROL, 0x52430001u, RC_ADDR_TX, 777,
                         0xA5C3, RC_CB_FLAG_ACK_REQ };
    uint8_t frame[RC_CB_FRAME_SIZE];
    CHECK(rc_cb_encode(&cb, frame, sizeof(frame)) == RC_CB_FRAME_SIZE);
    rc_cb_frame_t dec;
    CHECK(rc_cb_decode(frame, sizeof(frame), &dec));
    CHECK(dec.type == RC_CB_CONTROL && dec.pair_id == 0x52430001u);
    CHECK(dec.seq == 777 && dec.mask == 0xA5C3 && dec.aux == RC_CB_FLAG_ACK_REQ);
    frame[8] ^= 0xFF;
    CHECK(!rc_cb_decode(frame, sizeof(frame), &dec));      /* CRC ловит */
    CHECK(!rc_cb_decode(frame, 5, &dec));                  /* короткое — мусор */
    rc_cb_encode(&cb, frame, sizeof(frame));               /* вернуть целый */

    /* Маска <-> каналы */
    uint16_t ch[16], back[16];
    for (int i = 0; i < 16; i++) ch[i] = (0xA5C3 >> i) & 1 ? 2000 : 1000;
    CHECK(rc_cb_mask_from_channels(ch, 16) == 0xA5C3);
    rc_cb_channels_from_mask(0xA5C3, back, 16);
    CHECK(memcmp(ch, back, sizeof(ch)) == 0);

    /* Полный CONTROL -> CB -> полный: пара, seq и маска целы */
    rc_frame_t full, full2;
    rc_control_build(&full, 0x52430001u, RC_ADDR_TX, 4242, ch, 16);
    CHECK(rc_cb_from_control(&full, &cb, true));
    CHECK(cb.mask == 0xA5C3 && cb.seq == 4242 && (cb.aux & RC_CB_FLAG_ACK_REQ));
    CHECK(rc_cb_to_control(&cb, &full2));
    uint16_t out_ch[32];
    uint8_t n = 0;
    CHECK(rc_control_parse(&full2, out_ch, 32, &n) && n == 16);
    CHECK(memcmp(ch, out_ch, sizeof(ch)) == 0);
    CHECK(full2.pair_id == full.pair_id && full2.seq == full.seq);

    /* Телеметрия -> CB -> телеметрия: входы и батарея целы */
    memset(&full, 0, sizeof(full));
    full.type = RC_MSG_TELEMETRY; full.pair_id = 7;
    full.src = RC_ADDR_RX; full.seq = 99;
    rc_tlm_add_u16(&full, RC_TLM_BATT_MV, 7400);
    rc_tlm_add_u32(&full, RC_TLM_RX_INPUTS, 0x5);
    CHECK(rc_cb_from_telemetry(&full, &cb));
    CHECK(cb.mask == 0x5 && cb.aux == 7400);
    cb.type = RC_CB_ACK;                                   /* ACK несёт ту же телеметрию */
    CHECK(rc_cb_to_telemetry(&cb, &full2));
    uint16_t batt; uint32_t inputs;
    CHECK(rc_tlm_get_u16(&full2, RC_TLM_BATT_MV, &batt) && batt == 7400);
    CHECK(rc_tlm_get_u32(&full2, RC_TLM_RX_INPUTS, &inputs) && inputs == 0x5);

    /* Время посылки: тоны ~0.38 с, с PTT lead/tail ~0.53 с как в разборе */
    uint32_t air = rc_afsk_airtime_ms(RC_CB_PREAMBLE_MS, RC_CB_FRAME_SIZE);
    CHECK(air > 350 && air < 400);
    uint32_t total = air + RC_CB_PTT_LEAD_MS + RC_CB_PTT_TAIL_MS;
    CHECK(total > 480 && total < 580);
    printf("посылка CB: тоны %lu мс, с PTT %lu мс\n",
           (unsigned long)air, (unsigned long)total);

    /* Модем loopback: четыре канала, разная фаза старта */
    rc_cb_encode(&cb, frame, sizeof(frame));   /* cb сейчас ACK с телеметрией */
    cb.type = RC_CB_CONTROL; cb.mask = 0xA5C3; cb.seq = 777;
    cb.aux = RC_CB_FLAG_ACK_REQ;
    rc_cb_encode(&cb, frame, sizeof(frame));
    for (int mode = 0; mode < 4; mode++) {
        uint8_t out[32];
        size_t olen = 0;
        int got = loopback(frame, mode, 13 + mode * 37, out, &olen);
        CHECK(got == 1);                      /* дублей соседних фаз нет */
        CHECK(olen == RC_CB_FRAME_SIZE);
        CHECK(rc_cb_decode(out, olen, &dec));
        CHECK(dec.mask == 0xA5C3 && dec.seq == 777);
    }

    /* Голосоподобная помеха перед посылкой не даёт ложного кадра,
     * а посылка после неё всё равно принимается */
    {
        rc_afsk_rx_t rx;
        rc_afsk_rx_init(&rx, RC_CB_FRAME_SIZE);
        uint8_t out[32];
        size_t olen = 0;
        int got = 0;
        for (int i = 0; i < 9600; i++) {       /* секунда тона 800 Гц + шум */
            int v = (int)(6000 * sin(2 * M_PI * 800 * i / 9600)) + noise(1500);
            if (rc_afsk_rx_push(&rx, (int16_t)v, out, sizeof(out), &olen)) {
                rc_cb_frame_t d;
                if (rc_cb_decode(out, olen, &d)) got++;   /* валидных быть не должно */
            }
        }
        CHECK(got == 0);
        rc_afsk_tx_t tx;
        rc_afsk_tx_init(&tx, frame, sizeof(frame), RC_CB_PREAMBLE_MS, 12000);
        int16_t s;
        while (rc_afsk_tx_next_sample(&tx, &s))
            if (rc_afsk_rx_push(&rx, s, out, sizeof(out), &olen)) got++;
        CHECK(got == 1);
        CHECK(rc_cb_decode(out, olen, &dec) && dec.mask == 0xA5C3);
    }

    /* Профиль failsafe CB: HOLD ~10 с, preset после 15 с, возврат серией */
    rc_failsafe_cfg_t cfg = { RC_CB_HOLD_MS, RC_CB_FAILSAFE_MS,
                              RC_CB_RECOVER_FRAMES };
    CHECK(RC_CB_HOLD_MS >= 9000 && RC_CB_HOLD_MS <= 11000);
    rc_failsafe_t fs;
    rc_failsafe_init(&fs);
    rc_failsafe_on_frame(&fs, &cfg, 0);
    rc_failsafe_on_frame(&fs, &cfg, 4000);     /* refresh через 4 с */
    CHECK(fs.state == RC_LINK_OK);
    CHECK(rc_failsafe_tick(&fs, &cfg, 13000) == RC_LINK_OK);       /* 9 с тишины */
    CHECK(rc_failsafe_tick(&fs, &cfg, 15000) == RC_LINK_HOLD);     /* 11 с */
    CHECK(rc_failsafe_tick(&fs, &cfg, 20000) == RC_LINK_FAILSAFE); /* 16 с */
    rc_failsafe_on_frame(&fs, &cfg, 21000);
    CHECK(fs.state == RC_LINK_FAILSAFE);       /* одного кадра мало */
    rc_failsafe_on_frame(&fs, &cfg, 25000);
    CHECK(fs.state == RC_LINK_OK);

    printf("OK: %d проверок\n", passed);
    return 0;
}
