#ifndef OTA_RECEIVER_H
#define OTA_RECEIVER_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "boot_config.h"

/*
 * Приём образа кусками для стенда Nucleo: UART, без внешней Flash.
 * Чистая логика без HAL, тестируется на хосте. Транспорт и запись во
 * Flash задаются callback-ами проекта.
 *
 * Кадр: 'O' 'T' type seq:u16le offset:u32le len:u16le crc16:u16le payload
 * CRC16-CCITT считается по type..payload. Ответ ACK/NACK собирает
 * ota_build_ack().
 */
#define OTA_CHUNK_MAX 1024U
#define OTA_FRAME_HEADER_SIZE 13U

enum {
    OTA_MSG_MANIFEST = 1,
    OTA_MSG_DATA = 2,
    OTA_MSG_FINISH = 3,
    OTA_MSG_ABORT = 4,
    OTA_MSG_ACK = 0x81
};

typedef enum {
    OTA_STATE_IDLE = 0,
    OTA_STATE_RECEIVING,
    OTA_STATE_DONE,
    OTA_STATE_ERROR
} ota_state_t;

typedef enum {
    OTA_OK = 0,
    OTA_ERR_FRAME,
    OTA_ERR_STATE,
    OTA_ERR_MANIFEST,
    OTA_ERR_OFFSET,
    OTA_ERR_FLASH,
    OTA_ERR_VERIFY,
    OTA_ERR_VERSION
} ota_status_t;

typedef struct {
    uint32_t image_size;
    uint32_t image_crc32;
    uint32_t image_version;
    /* В серьёзном проекте здесь подпись манифеста/образа и её проверка
     * в verify_image(). CRC32 сам по себе подлинность не даёт. */
} ota_manifest_t;

typedef struct {
    void *ctx;
    bool (*erase_slot)(void *ctx, unsigned slot);
    bool (*write_chunk)(void *ctx, unsigned slot, uint32_t offset,
                        const uint8_t *data, size_t len);
    bool (*verify_image)(void *ctx, unsigned slot,
                         const ota_manifest_t *manifest);
    bool (*stage_pending)(void *ctx, unsigned slot,
                          const ota_manifest_t *manifest);
} ota_ops_t;

typedef struct {
    ota_state_t state;
    ota_ops_t ops;
    unsigned target_slot;
    uint32_t min_version;
    ota_manifest_t manifest;
    uint32_t next_offset;
    uint16_t expected_seq;
} ota_receiver_t;

uint16_t ota_crc16(const uint8_t *data, size_t len);
void ota_receiver_init(ota_receiver_t *rx, const ota_ops_t *ops,
                       unsigned target_slot, uint32_t min_version);

/* Один целый кадр. Возвращает статус для ACK; next_offset в rx. */
ota_status_t ota_receiver_frame(ota_receiver_t *rx, const uint8_t *frame,
                                size_t frame_len);

size_t ota_build_ack(uint8_t *out, size_t out_cap, uint16_t seq,
                     ota_status_t status, uint32_t next_offset);

#endif
