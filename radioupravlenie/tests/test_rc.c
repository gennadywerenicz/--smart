/* Хост-тесты протокола и логики: gcc, без железа.
 * Запуск: make -C tests && ./tests/test_rc */
#include <stdio.h>
#include <string.h>
#include <assert.h>
#include "../common/rc_protocol.h"
#include "../common/rc_logic.h"

static int passed;
#define CHECK(x) do { assert(x); passed++; } while (0)

int main(void)
{
    /* CONTROL roundtrip, 16 дискретных каналов */
    uint16_t ch[16], out[32]; uint8_t n = 0;
    for (int i = 0; i < 16; i++) ch[i] = (i % 3 == 0) ? 2000 : 1000;
    rc_frame_t f, g;
    rc_control_build(&f, 0x1234, RC_ADDR_TX, 42, ch, 16);
    uint8_t buf[RC_MAX_FRAME];
    size_t len = rc_frame_encode(&f, buf, sizeof(buf));
    CHECK(len == RC_HEADER_SIZE + 33 + 2);
    CHECK(rc_frame_decode(buf, len, &g));
    CHECK(g.pair_id == 0x1234 && g.seq == 42 && g.type == RC_MSG_CONTROL);
    CHECK(rc_control_parse(&g, out, 32, &n) && n == 16);
    CHECK(memcmp(ch, out, sizeof(ch)) == 0);

    /* Битый CRC / мусор отбрасываются */
    buf[20] ^= 0xFF;
    CHECK(!rc_frame_decode(buf, len, &g));
    CHECK(!rc_frame_decode(buf, 5, &g));

    /* 32 канала влезают, 33 — нет */
    uint16_t ch32[32]; for (int i = 0; i < 32; i++) ch32[i] = 1500;
    CHECK(rc_control_build(&f, 1, RC_ADDR_TX, 1, ch32, 32) == 65);
    CHECK(rc_control_build(&f, 1, RC_ADDR_TX, 1, ch32, 33) == 0);

    /* Телеметрия TLV: известные теги читаются, незнакомые пропускаются */
    memset(&f, 0, sizeof(f));
    f.type = RC_MSG_TELEMETRY; f.pair_id = 7; f.src = RC_ADDR_RX; f.seq = 9;
    CHECK(rc_tlm_add_u16(&f, RC_TLM_BATT_MV, 7400));
    CHECK(rc_tlm_add_i8(&f, RC_TLM_RSSI_DBM, -67));
    CHECK(rc_tlm_add_u8(&f, 200, 55));            /* будущий тег */
    CHECK(rc_tlm_add_u8(&f, RC_TLM_LINK_Q, 92));
    len = rc_frame_encode(&f, buf, sizeof(buf));
    CHECK(rc_frame_decode(buf, len, &g));
    uint16_t batt; int8_t rssi; uint8_t q;
    CHECK(rc_tlm_get_u16(&g, RC_TLM_BATT_MV, &batt) && batt == 7400);
    CHECK(rc_tlm_get_i8(&g, RC_TLM_RSSI_DBM, &rssi) && rssi == -67);
    CHECK(rc_tlm_get_u8(&g, RC_TLM_LINK_Q, &q) && q == 92);
    CHECK(!rc_tlm_get_u16(&g, RC_TLM_FAILSAFE_N, &batt));

    /* Failsafe-автомат: NO_SIGNAL -> OK (серия) -> HOLD -> FAILSAFE -> OK */
    rc_failsafe_cfg_t cfg = { 250, 1000, 3 };
    rc_failsafe_t fs; rc_failsafe_init(&fs);
    CHECK(rc_failsafe_tick(&fs, &cfg, 0) == RC_LINK_NO_SIGNAL);
    rc_failsafe_on_frame(&fs, &cfg, 100);
    rc_failsafe_on_frame(&fs, &cfg, 120);
    CHECK(fs.state == RC_LINK_NO_SIGNAL);         /* двух кадров мало */
    rc_failsafe_on_frame(&fs, &cfg, 140);
    CHECK(fs.state == RC_LINK_OK);
    CHECK(rc_failsafe_tick(&fs, &cfg, 300) == RC_LINK_OK);
    CHECK(rc_failsafe_tick(&fs, &cfg, 500) == RC_LINK_HOLD);
    CHECK(rc_failsafe_tick(&fs, &cfg, 2000) == RC_LINK_FAILSAFE);
    CHECK(fs.failsafe_count == 1);
    rc_failsafe_on_frame(&fs, &cfg, 2100);        /* один кадр не воскрешает */
    CHECK(fs.state == RC_LINK_FAILSAFE);
    rc_failsafe_on_frame(&fs, &cfg, 2120);
    rc_failsafe_on_frame(&fs, &cfg, 2140);
    CHECK(fs.state == RC_LINK_OK);

    /* Dedup и свежесть seq с переполнением */
    rc_dedup_t d; rc_dedup_init(&d);
    memset(&f, 0, sizeof(f)); f.pair_id = 5; f.src = 1; f.type = 1; f.seq = 100;
    CHECK(!rc_dedup_seen(&d, &f));
    CHECK(rc_dedup_seen(&d, &f));                 /* повтор по кругу */
    f.seq = 101; CHECK(!rc_dedup_seen(&d, &f));
    CHECK(rc_seq_newer(101, 100));
    CHECK(rc_seq_newer(0, 65535));                /* переполнение u16 */
    CHECK(!rc_seq_newer(100, 101));

    /* Airtime LoRa: SF7/BW125 кадр 33 байта ~ 60..80 мс; SF12 — секунды */
    uint32_t a7 = rc_lora_airtime_ms(125000, 7, 1, 33);
    uint32_t a12 = rc_lora_airtime_ms(125000, 12, 1, 33);
    CHECK(a7 > 40 && a7 < 100);
    CHECK(a12 > 1500);
    printf("airtime SF7=%lu мс SF12=%lu мс\n", (unsigned long)a7, (unsigned long)a12);

    /* Duty 1%: час бюджета = 36 с эфира; исчерпание и пополнение */
    rc_duty_t duty; rc_duty_init(&duty, 3600000, 10, 0);
    CHECK(rc_duty_allow(&duty, 36000, 0));
    CHECK(!rc_duty_allow(&duty, 100, 0));
    CHECK(rc_duty_allow(&duty, 100, 20000));      /* за 20 с набежало 200 мс */

    /* Стик (задел под аналог): центр, края, мёртвая зона */
    rc_stick_cfg_t sc = { 200, 2048, 3900, 5, 0, false };
    CHECK(rc_stick_map(&sc, 2048) == 1500);
    CHECK(rc_stick_map(&sc, 3900) == 2000);
    CHECK(rc_stick_map(&sc, 200) == 1000);
    CHECK(rc_stick_map(&sc, 2100) == 1500);

    printf("OK: %d проверок\n", passed);
    return 0;
}
