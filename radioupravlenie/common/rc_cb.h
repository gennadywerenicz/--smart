/* Короткий кадр CB-моста 27 МГц (AFSK 1200 бод поверх заводской станции).
 * Полный протокол проекта (rc_protocol.h) для CB слишком длинный:
 * эфир медленный, поэтому дискретные каналы едут одной маской 16 бит.
 * Чистый C, без ESP-IDF: тестируется на хосте.
 * Идея: Геннадий Веренич · Реализация: Muse
 *
 * Кадр фиксированной длины 14 байт (little-endian):
 *   [0]    версия<<4 | тип (RC_CB_*)
 *   [1..4] pair_id u32 — та же привязка пары, что в основном протоколе
 *   [5]    src: 1=TX, 2=RX (RC_ADDR_*)
 *   [6..7] seq u16: CONTROL — seq передатчика, ACK — seq подтверждаемой
 *          команды, TELEMETRY — seq телеметрии приёмника
 *   [8..9] mask u16: CONTROL — маска каналов 1..16 (бит N = канал N+1 вкл),
 *          TELEMETRY/ACK — маска дискретных входов-датчиков RX
 *   [10..11] aux u16: CONTROL — флаги (RC_CB_FLAG_*),
 *          TELEMETRY/ACK — напряжение батареи RX, мВ (0 = не измеряется)
 *   [12..13] crc16 CRC-16/CCITT-FALSE по байтам [0..11]
 *
 * Синхрослово и преамбулу добавляет модем (rc_afsk.h), здесь только кадр. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
#include "rc_protocol.h"

#define RC_CB_FRAME_SIZE 14
#define RC_CB_CHANNELS   16   /* дискретных каналов через CB-мост */

enum rc_cb_type {
    RC_CB_CONTROL   = 1,  /* TX -> RX: маска каналов */
    RC_CB_TELEMETRY = 2,  /* RX -> TX: входы-датчики + батарея */
    RC_CB_ACK       = 3,  /* RX -> TX: подтверждение команды + та же телеметрия */
    RC_CB_BIND      = 4,  /* TX -> RX: привязка pair_id */
    RC_CB_HEARTBEAT = 5,  /* живость без каналов */
};

/* Флаги в aux кадра CONTROL. */
#define RC_CB_FLAG_ACK_REQ 0x0001u  /* прошу ACK: маска изменилась, важно доставить */

typedef struct {
    uint8_t  type;      /* RC_CB_* */
    uint32_t pair_id;
    uint8_t  src;       /* RC_ADDR_TX / RC_ADDR_RX */
    uint16_t seq;
    uint16_t mask;
    uint16_t aux;
} rc_cb_frame_t;

/* Сериализация в 14 байт. Возвращает RC_CB_FRAME_SIZE или 0 при ошибке. */
size_t rc_cb_encode(const rc_cb_frame_t *f, uint8_t *out, size_t out_cap);
/* Разбор с проверкой версии/типа/CRC. false = мусор, кадр игнорировать. */
bool   rc_cb_decode(const uint8_t *buf, size_t len, rc_cb_frame_t *out);

/* Маска <-> каналы основного протокола (1000=выкл, 2000=вкл). */
uint16_t rc_cb_mask_from_channels(const uint16_t *ch, uint8_t n);
void     rc_cb_channels_from_mask(uint16_t mask, uint16_t *ch, uint8_t cap);

/* Перевод между полным кадром проекта и коротким CB-кадром.
 * CONTROL: берутся первые 16 каналов, остальные через CB не едут.
 * TELEMETRY: в CB влезают только входы-датчики и батарея; RSSI/link/
 * счётчик failsafe через CB не передаются — честно, эфир дорогой. */
bool rc_cb_from_control(const rc_frame_t *full, rc_cb_frame_t *cb, bool ack_req);
bool rc_cb_to_control(const rc_cb_frame_t *cb, rc_frame_t *full);
bool rc_cb_from_telemetry(const rc_frame_t *full, rc_cb_frame_t *cb);
bool rc_cb_to_telemetry(const rc_cb_frame_t *cb, rc_frame_t *full);
