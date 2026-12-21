/* Протокол радиоуправления: один кадр для ESP-NOW и LoRa.
 * Идея: Геннадий Веренич · Реализация: Muse
 *
 * Кадр (все многобайтовые поля little-endian):
 *   magic[2]  'R','C'
 *   ver       версия протокола (1)
 *   type      RC_MSG_*
 *   pair_id   u32  идентификатор пары TX/RX (привязка)
 *   src       u8   адрес отправителя (1=TX, 2=RX, 16..=мосты)
 *   dst       u8   адрес получателя, 0xFF = всем своей пары
 *   seq       u16  счётчик кадров отправителя (dedup, свежесть)
 *   hop       u8   сколько мостов прошёл кадр (защита от петель)
 *   len       u8   длина payload
 *   payload[len]
 *   crc16     u16  CRC-16/CCITT-FALSE по всему кадру до CRC
 *
 * CONTROL payload: chan_count u8, затем chan_count * u16 (1000..2000 мкс,
 *   1500 = нейтраль). До RC_MAX_CHANNELS каналов; лишние каналы
 *   приёмник игнорирует, недостающие держит в нейтрали/failsafe.
 * TELEMETRY payload: TLV-записи {tag u8, len u8, value[len]} — расширяемо
 *   без смены версии: старые прошивки пропускают незнакомые теги.
 * BIND payload: пустой; сам факт кадра + pair_id + MAC отправителя.
 */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>

#define RC_PROTO_VER        1
#define RC_MAX_CHANNELS     32
#define RC_CH_MIN           1000
#define RC_CH_NEUTRAL       1500
#define RC_CH_MAX           2000
#define RC_HEADER_SIZE      14
#define RC_MAX_PAYLOAD      (1 + RC_MAX_CHANNELS * 2)   /* 65 */
#define RC_MAX_FRAME        (RC_HEADER_SIZE + RC_MAX_PAYLOAD + 2)
#define RC_ADDR_BROADCAST   0xFF
#define RC_ADDR_TX          1
#define RC_ADDR_RX          2
#define RC_ADDR_BRIDGE0     16

enum rc_msg_type {
    RC_MSG_CONTROL   = 1,  /* TX -> RX: каналы */
    RC_MSG_TELEMETRY = 2,  /* RX -> TX: обратная связь (обязательна) */
    RC_MSG_BIND      = 3,  /* TX -> RX: привязка */
    RC_MSG_HEARTBEAT = 4,  /* любой -> любой: живость без каналов */
    RC_MSG_CONFIG    = 5,  /* резерв: настройки по радио */
};

/* Теги телеметрии (TLV). Значение little-endian. */
enum rc_tlm_tag {
    RC_TLM_BATT_MV     = 1,  /* u16: напряжение питания RX, мВ */
    RC_TLM_RSSI_DBM    = 2,  /* i8:  RSSI последнего кадра на RX */
    RC_TLM_LINK_Q      = 3,  /* u8:  качество линка 0..100 % */
    RC_TLM_FAILSAFE_N  = 4,  /* u16: сколько раз срабатывал failsafe */
    RC_TLM_RX_STATE    = 5,  /* u8:  rc_link_state приёмника */
    RC_TLM_USER_ADC0   = 6,  /* u16: пользовательский АЦП RX (сырой) */
    RC_TLM_UPTIME_S    = 7,  /* u32: аптайм RX, с */
    RC_TLM_LORA_RSSI   = 8,  /* i8:  RSSI LoRa на мосту/RX */
    RC_TLM_LORA_SNR_Q  = 9,  /* i8:  SNR LoRa * 4 */
    RC_TLM_RX_INPUTS   = 10, /* u32: маска дискретных входов-датчиков RX */
    /* 100..255 — пользовательские расширения */
};

typedef struct {
    uint8_t  type;
    uint32_t pair_id;
    uint8_t  src, dst;
    uint16_t seq;
    uint8_t  hop;
    uint8_t  payload[RC_MAX_PAYLOAD];
    uint8_t  payload_len;
} rc_frame_t;

uint16_t rc_crc16(const uint8_t *data, size_t len);

/* Сериализация. Возвращает длину кадра или 0 при ошибке. */
size_t rc_frame_encode(const rc_frame_t *f, uint8_t *out, size_t out_cap);
/* Разбор с проверкой magic/версии/CRC. false = мусор, кадр игнорировать. */
bool   rc_frame_decode(const uint8_t *buf, size_t len, rc_frame_t *out);

/* CONTROL: собрать/разобрать каналы. ch значения зажимаются 1000..2000. */
size_t rc_control_build(rc_frame_t *f, uint32_t pair, uint8_t src, uint16_t seq,
                        const uint16_t *ch, uint8_t n);
bool   rc_control_parse(const rc_frame_t *f, uint16_t *ch, uint8_t cap, uint8_t *n_out);

/* TELEMETRY TLV: добавить запись; найти запись. */
bool rc_tlm_add(rc_frame_t *f, uint8_t tag, const void *val, uint8_t len);
bool rc_tlm_add_u16(rc_frame_t *f, uint8_t tag, uint16_t v);
bool rc_tlm_add_u32(rc_frame_t *f, uint8_t tag, uint32_t v);
bool rc_tlm_add_i8 (rc_frame_t *f, uint8_t tag, int8_t v);
bool rc_tlm_add_u8 (rc_frame_t *f, uint8_t tag, uint8_t v);
bool rc_tlm_get(const rc_frame_t *f, uint8_t tag, const uint8_t **val, uint8_t *len);
bool rc_tlm_get_u16(const rc_frame_t *f, uint8_t tag, uint16_t *v);
bool rc_tlm_get_i8 (const rc_frame_t *f, uint8_t tag, int8_t *v);
bool rc_tlm_get_u8 (const rc_frame_t *f, uint8_t tag, uint8_t *v);
bool rc_tlm_get_u32(const rc_frame_t *f, uint8_t tag, uint32_t *v);
