/* AFSK-модем 1200 бод для CB-моста: тоны 1200 Гц (mark, бит 1) и
 * 2200 Гц (space, бит 0), как Bell 202. Чистый C, без железа:
 * модулятор отдаёт биты/отсчёты, демодулятор ест отсчёты АЦП.
 * Тестируется на хосте полным loopback-ом. Идея: Геннадий Веренич ·
 * Реализация: Muse
 *
 * Поток бит на передаче:
 *   преамбула 1010... (приёмник и шумодав станции просыпаются,
 *   демодулятор находит битовую фазу) -> синхрослово 0xD391 ->
 *   кадр, старший бит первым -> хвост 1010... (шумодав не хлопает
 *   прямо по последнему биту).
 *
 * Демодулятор: на каждый отсчёт — энергии тонов Гёрцелем по окну
 * в один бит (8 отсчётов при 9600 Гц). Битовая фаза неизвестна,
 * поэтому 8 параллельных искателей синхрослова, по одному на фазу
 * отсчёта: у кого окно совпало с границами битов, тот и поймает
 * синхрослово. Ложный захват от голоса/шума отбрасывает CRC кадра,
 * остальные искатели при этом не останавливаются. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

#define RC_AFSK_SAMPLE_RATE   9600
#define RC_AFSK_BAUD          1200
#define RC_AFSK_SAMPLES_PER_BIT (RC_AFSK_SAMPLE_RATE / RC_AFSK_BAUD)  /* 8 */
#define RC_AFSK_MARK_HZ       1200   /* бит 1 */
#define RC_AFSK_SPACE_HZ      2200   /* бит 0 */
#define RC_AFSK_SYNC          0xD391u
#define RC_AFSK_TAIL_BITS     24
#define RC_AFSK_MAX_FRAME     32     /* байт; CB-кадр 14, запас есть */

/* Сколько миллисекунд займёт посылка: преамбула + синхрослово +
 * кадр + хвост, без включения передатчика (PTT lead/tail — снаружи). */
uint32_t rc_afsk_airtime_ms(uint32_t preamble_ms, size_t frame_len);

/* --- Модулятор --- */
typedef struct {
    const uint8_t *data;
    size_t   len;
    uint32_t preamble_bits;
    uint32_t bit_index;      /* какой бит по счёту отдаём */
    uint32_t total_bits;
    uint8_t  sample_in_bit;  /* для генерации отсчётов */
    int      cur_bit;        /* -1 = ещё не взят */
    float    phase;          /* фаза синуса, непрерывная между битами */
    int16_t  amplitude;
} rc_afsk_tx_t;

void rc_afsk_tx_init(rc_afsk_tx_t *tx, const uint8_t *data, size_t len,
                     uint32_t preamble_ms, int16_t amplitude);
/* Следующий бит потока: 0/1, или -1 когда поток кончился.
 * Прошивка этим переключает тон LEDC; хост-тесты — проверяют поток. */
int rc_afsk_tx_next_bit(rc_afsk_tx_t *tx);
/* Следующий отсчёт синуса (9600 Гц). false = посылка кончилась. */
bool rc_afsk_tx_next_sample(rc_afsk_tx_t *tx, int16_t *out);

/* --- Демодулятор --- */
typedef struct {
    uint16_t shift;                     /* искатель синхрослова */
    bool     collecting;                /* синхрослово поймано, собираем кадр */
    uint8_t  bytes[RC_AFSK_MAX_FRAME];
    uint8_t  byte_count;
    uint8_t  bit_count;
    uint8_t  cur_byte;
} rc_afsk_hunter_t;

typedef struct {
    size_t   expect_len;                /* длина кадра, байт (фиксированная) */
    int16_t  window[RC_AFSK_SAMPLES_PER_BIT];
    uint8_t  wpos;
    uint32_t sample_count;
    float    cos_mark[RC_AFSK_SAMPLES_PER_BIT];
    float    sin_mark[RC_AFSK_SAMPLES_PER_BIT];
    float    cos_space[RC_AFSK_SAMPLES_PER_BIT];
    float    sin_space[RC_AFSK_SAMPLES_PER_BIT];
    rc_afsk_hunter_t hunter[RC_AFSK_SAMPLES_PER_BIT];
    float    level;                     /* сглаженная амплитуда тонов, отсчёты АЦП */
    uint32_t sync_count;                /* сколько раз ловили синхрослово */
    uint8_t  last_frame[RC_AFSK_MAX_FRAME]; /* последний выданный кадр: соседние */
    uint32_t last_frame_sample;         /* фазы декодируют тот же кадр дублями, */
    bool     last_frame_valid;          /* одинаковые подряд не выдаём дважды */
} rc_afsk_rx_t;

void rc_afsk_rx_init(rc_afsk_rx_t *rx, size_t expect_len);
/* Скормить один отсчёт (центр = 0). true = кадр собран целиком,
 * байты в out (CRC проверяет вызывающий, rc_cb_decode). */
bool rc_afsk_rx_push(rc_afsk_rx_t *rx, int16_t sample,
                     uint8_t *out, size_t out_cap, size_t *out_len);
