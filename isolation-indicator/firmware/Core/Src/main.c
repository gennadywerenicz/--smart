#include "board.h"
#include "iso_eval.h"
#include "config.h"
#include <stdint.h>
#include <stdbool.h>

/* Главный цикл без блокировок: выборки 10 мс, оценка 100 мс,
 * кадр в логгер 1 с и сразу при смене состояния. */

static uint16_t crc16_ccitt(const char *s)
{
    uint16_t crc = 0xFFFF;
    while (*s) {
        crc ^= (uint16_t)(uint8_t)*s++ << 8;
        for (int i = 0; i < 8; i++)
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

/* Мини-форматирование без printf: прошивка маленькая, libc не тянем. */
static char *put_str(char *p, const char *s) { while (*s) *p++ = *s++; return p; }
static char *put_u32(char *p, uint32_t v)
{
    char buf[11]; int n = 0;
    if (!v) { *p++ = '0'; return p; }
    while (v) { buf[n++] = (char)('0' + v % 10); v /= 10; }
    while (n) *p++ = buf[--n];
    return p;
}
static char *put_i32(char *p, int32_t v)
{
    if (v < 0) { *p++ = '-'; return put_u32(p, (uint32_t)(-v)); }
    return put_u32(p, (uint32_t)v);
}
static char *put_hex16(char *p, uint16_t v)
{
    const char *h = "0123456789ABCDEF";
    for (int i = 12; i >= 0; i -= 4) *p++ = h[(v >> i) & 0xF];
    return p;
}

/* Кадр логгеру: $ISO,СОСТОЯНИЕ,U+мВ,U-мВ,сдвиг_промилле,R_кОм,флаги*CRC16
 * флаги: бит0 = авария канала. CRC16-CCITT по телу между $ и *. */
static void send_frame(const iso_result_t *r)
{
    char buf[96]; char *p = buf;
    *p++ = '$';
    char *body = p;
    p = put_str(p, "ISO,");
    p = put_str(p, iso_state_name(r->state)); *p++ = ',';
    p = put_i32(p, r->u_plus_mv);  *p++ = ',';
    p = put_i32(p, r->u_minus_mv); *p++ = ',';
    p = put_i32(p, r->shift_permille); *p++ = ',';
    p = put_u32(p, r->r_iso_kohm); *p++ = ',';
    p = put_u32(p, r->channel_fault ? 1u : 0u);
    *p = '\0';
    uint16_t crc = crc16_ccitt(body);
    *p++ = '*'; p = put_hex16(p, crc);
    *p++ = '\r'; *p++ = '\n'; *p = '\0';
    board_uart_write(buf);
}

static void show_state(iso_state_t s, uint32_t now_ms)
{
    /* Шкала словами, а не цифрами: обыватель видит состояние, не МОмы.
     * Мигание — только у «на грани» и «не меряется», чтобы отличать
     * от ровных состояний даже боковым зрением. */
    bool blink = (now_ms / 500) & 1u;
    board_led(CFG_LED_EXCELLENT,  s == ISO_EXCELLENT);
    board_led(CFG_LED_GOOD,       s == ISO_GOOD);
    board_led(CFG_LED_MARGINAL,   s == ISO_MARGINAL && blink);
    board_led(CFG_LED_NO_MEASURE, s == ISO_NO_MEASURE && blink);
    board_led(CFG_LED_BREAKDOWN,  s == ISO_BREAKDOWN);
    /* Пищалка только при пробое, короткими импульсами: орёт, но не
     * сводит с ума и не маскирует остальные звуки машины. */
    board_buzzer(s == ISO_BREAKDOWN && ((now_ms / 250) & 1u));
}

int main(void)
{
    board_init();
    iso_state_t prev = ISO_NO_MEASURE;
    iso_result_t res = { .state = ISO_NO_MEASURE };
    uint32_t sum_p = 0, sum_m = 0; int n = 0;
    bool adc_ok = false;
    uint32_t last_sample = 0, last_eval = 0, last_uart = 0;

    board_uart_write("$ISO,BOOT," CFG_FIRMWARE_VERSION "\r\n");

    for (;;) {
        uint32_t now = board_millis();
        board_watchdog_feed();

        if (now - last_sample >= CFG_SAMPLE_PERIOD_MS) {
            last_sample = now;
            uint16_t rp, rm;
            if (board_adc_read(0, &rp) && board_adc_read(1, &rm)) {
                sum_p += rp; sum_m += rm; n++;
            } else {
                adc_ok = false; /* канал не отвечает — честная авария */
            }
        }

        if (now - last_eval >= CFG_EVAL_PERIOD_MS) {
            last_eval = now;
            adc_ok = board_adc_selftest();
            uint16_t ref_raw;
            if (board_adc_read(3, &ref_raw)) {
                int32_t ref_mv = ref_raw * CFG_ADC_VREF_MV / CFG_ADC_FULL_SCALE;
                if (ref_mv < 1500 || ref_mv > 1800) adc_ok = false; /* опора умерла */
            } else adc_ok = false;
            if (n > 0) {
                /* Код АЦП -> мВ на узле делителя -> мВ шины к кузову.
                 * Канал минуса: делитель включён так, что напряжение
                 * узла положительно, знак возвращаем здесь. */
                int32_t avg_p = (int32_t)(sum_p / (uint32_t)n);
                int32_t avg_m = (int32_t)(sum_m / (uint32_t)n);
                int32_t node_p_mv = avg_p * CFG_ADC_VREF_MV / CFG_ADC_FULL_SCALE;
                int32_t node_m_mv = avg_m * CFG_ADC_VREF_MV / CFG_ADC_FULL_SCALE;
                int32_t u_p = (int32_t)(((int64_t)(node_p_mv - CFG_MIDREF_MV) *
                                         CFG_DIVIDER_RATIO_X100) / 100);
                int32_t u_m = (int32_t)(((int64_t)(node_m_mv - CFG_MIDREF_MV) *
                                         CFG_DIVIDER_RATIO_X100) / 100);
                res = iso_evaluate(u_p, u_m, adc_ok, prev);
                sum_p = sum_m = 0; n = 0;
            } else {
                res = iso_evaluate(0, 0, false, prev);
            }
            if (res.state != prev) {
                send_frame(&res);   /* смена состояния — сразу в логгер */
                last_uart = now;
                prev = res.state;
            }
        }

        if (now - last_uart >= CFG_UART_PERIOD_MS) {
            last_uart = now;
            send_frame(&res);
        }
        show_state(res.state, now);
    }
}
