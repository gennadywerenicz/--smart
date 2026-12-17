#pragma once
#include <stddef.h>
#include <stdint.h>
/* Приём строки до '\n': байт за байтом, терминатор всегда на месте.
   Возвращает 1, когда строка готова в buf. Слишком длинная строка сбрасывается. */
typedef struct { char *buf; size_t cap; size_t len; int overflow; } line_rx_t;
static inline void line_rx_init(line_rx_t *r, char *buf, size_t cap) {
    r->buf = buf; r->cap = cap; r->len = 0; r->overflow = 0;
    if (cap) buf[0] = '\0';
}
static inline int line_rx_push(line_rx_t *r, char ch) {
    if (ch == '\r') return 0;
    if (ch == '\n') {
        if (r->cap) r->buf[r->len < r->cap ? r->len : r->cap - 1] = '\0';
        r->len = 0;
        int ov = r->overflow; r->overflow = 0;
        return ov ? -1 : 1; /* -1: строка была длиннее буфера */
    }
    if (r->len + 1 < r->cap) { r->buf[r->len++] = ch; r->buf[r->len] = '\0'; }
    else r->overflow = 1;
    return 0;
}
/* JSON без float printf: ток в миллиамперах целым числом.
   {"i_ma":12500,"t":45} — Python делит на 1000. Так не нужна
   поддержка %f в newlib (на STM32 она часто выключена ради размера). */
int format_telemetry_json(char *out, size_t cap, int32_t current_ma, int32_t temp_c);
