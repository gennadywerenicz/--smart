/* Логика без железа: failsafe-автомат, dedup мостов, лимит эфира LoRa,
 * отображение стика в канал. Чистый C, тестируется на хосте. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "rc_protocol.h"

/* --- Состояние линка приёмника (конечный автомат, не вложенные if) --- */
enum rc_link_state {
    RC_LINK_NO_SIGNAL = 0,  /* с включения ещё не было валидных кадров */
    RC_LINK_OK        = 1,  /* кадры идут: выходы = каналы */
    RC_LINK_HOLD      = 2,  /* короткая потеря: держим последние значения */
    RC_LINK_FAILSAFE  = 3,  /* долгая потеря: выходы = preset из конфига */
};

typedef struct {
    uint32_t hold_ms;        /* сколько держать последние значения */
    uint32_t failsafe_ms;    /* после этого — preset (failsafe_ms > hold_ms) */
    uint8_t  recover_frames; /* сколько валидных кадров подряд для возврата в OK */
} rc_failsafe_cfg_t;

typedef struct {
    enum rc_link_state state;
    uint32_t last_frame_ms;
    uint8_t  good_streak;
    uint16_t failsafe_count;
    bool     ever_ok;
} rc_failsafe_t;

void rc_failsafe_init(rc_failsafe_t *fs);
/* Вызывать при каждом валидном CONTROL кадре своей пары. */
void rc_failsafe_on_frame(rc_failsafe_t *fs, const rc_failsafe_cfg_t *cfg, uint32_t now_ms);
/* Вызывать периодически (каждые 10..20 мс). Возвращает состояние. */
enum rc_link_state rc_failsafe_tick(rc_failsafe_t *fs, const rc_failsafe_cfg_t *cfg, uint32_t now_ms);

/* --- Dedup: мост не должен гонять один кадр по кругу --- */
#define RC_DEDUP_SIZE 64
typedef struct {
    struct { uint32_t pair; uint8_t src; uint8_t type; uint16_t seq; bool used; }
        e[RC_DEDUP_SIZE];
    uint8_t head;
} rc_dedup_t;
void rc_dedup_init(rc_dedup_t *d);
/* true = кадр уже видели (не пересылать); false = новый, запомнили. */
bool rc_dedup_seen(rc_dedup_t *d, const rc_frame_t *f);

/* Сравнение seq с учётом переполнения u16: a новее b? */
bool rc_seq_newer(uint16_t a, uint16_t b);

/* --- Лимит эфирного времени LoRa (duty cycle) ---
 * Скользящий бюджет: за окно window_ms суммарный airtime не больше
 * duty_permille/1000 * window_ms. Консервативно и просто: токен-бакет
 * с пополнением по времени. */
typedef struct {
    uint32_t window_ms;
    uint16_t duty_permille;   /* 10 = 1% */
    int32_t  budget_ms;       /* доступный airtime сейчас */
    uint32_t last_ms;
} rc_duty_t;
void rc_duty_init(rc_duty_t *d, uint32_t window_ms, uint16_t duty_permille, uint32_t now_ms);
/* Можно ли передать кадр с airtime_ms; если да — списывает бюджет. */
bool rc_duty_allow(rc_duty_t *d, uint32_t airtime_ms, uint32_t now_ms);
/* Оценка airtime LoRa, мс: BW Гц, SF 7..12, CR 1..4 (4/5..4/8), payload байт.
 * Формула Semtech AN1200.13, preamble 8, явный заголовок, CRC включён. */
uint32_t rc_lora_airtime_ms(uint32_t bw_hz, uint8_t sf, uint8_t cr, uint8_t payload_len);

/* --- Стик АЦП -> канал 1000..2000 --- */
typedef struct {
    uint16_t adc_min, adc_center, adc_max;  /* калибровка */
    uint8_t  deadband_pct;                  /* мёртвая зона у центра, % хода */
    uint8_t  expo_pct;                      /* экспонента 0..100 (мягче у центра) */
    bool     invert;
} rc_stick_cfg_t;
uint16_t rc_stick_map(const rc_stick_cfg_t *cfg, uint16_t adc_raw);
