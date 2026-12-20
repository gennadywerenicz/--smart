#include "ota_receiver.h"

#include <string.h>

static uint16_t rd16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t rd32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static uint16_t crc16_update(uint16_t crc, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (unsigned bit = 0; bit < 8U; bit++) {
            crc = (crc & 0x8000U) ? (uint16_t)((crc << 1) ^ 0x1021U)
                                  : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

uint16_t ota_crc16(const uint8_t *data, size_t len)
{
    return crc16_update(0xFFFFU, data, len);
}

void ota_receiver_init(ota_receiver_t *rx, const ota_ops_t *ops,
                       unsigned target_slot, uint32_t min_version)
{
    memset(rx, 0, sizeof(*rx));
    rx->state = OTA_STATE_IDLE;
    rx->ops = *ops;
    rx->target_slot = target_slot;
    rx->min_version = min_version;
}

static ota_status_t fail(ota_receiver_t *rx, ota_status_t status)
{
    rx->state = OTA_STATE_ERROR;
    return status;
}

ota_status_t ota_receiver_frame(ota_receiver_t *rx, const uint8_t *frame,
                                size_t frame_len)
{
    if (frame_len < OTA_FRAME_HEADER_SIZE || frame[0] != 'O' ||
        frame[1] != 'T') {
        return OTA_ERR_FRAME;
    }
    uint8_t type = frame[2];
    uint16_t seq = rd16(&frame[3]);
    uint32_t offset = rd32(&frame[5]);
    uint16_t len = rd16(&frame[9]);
    uint16_t crc = rd16(&frame[11]);
    const uint8_t *payload = &frame[OTA_FRAME_HEADER_SIZE];
    if (frame_len != OTA_FRAME_HEADER_SIZE + len ||
        crc16_update(ota_crc16(&frame[2], 9U), payload, len) != crc) {
        return OTA_ERR_FRAME;
    }

    if (type == OTA_MSG_ABORT) {
        rx->state = OTA_STATE_IDLE;
        rx->next_offset = 0U;
        return OTA_OK;
    }

    if (type == OTA_MSG_MANIFEST) {
        if (rx->state != OTA_STATE_IDLE || len != 12U || seq != 0U ||
            offset != 0U) {
            return OTA_ERR_STATE;
        }
        rx->manifest.image_size = rd32(&payload[0]);
        rx->manifest.image_crc32 = rd32(&payload[4]);
        rx->manifest.image_version = rd32(&payload[8]);
        if (rx->manifest.image_size < BOOT_IMAGE_MIN_SIZE ||
            rx->manifest.image_size > SLOT_A_SIZE) {
            return fail(rx, OTA_ERR_MANIFEST);
        }
        if (rx->manifest.image_version < rx->min_version) {
            return fail(rx, OTA_ERR_VERSION);
        }
        /* Стираем только неактивный слот и только после манифеста.
         * Обрыв после этого места портит лишь неактивный слот:
         * подтверждённый образ продолжает запускаться. */
        if (!rx->ops.erase_slot(rx->ops.ctx, rx->target_slot)) {
            return fail(rx, OTA_ERR_FLASH);
        }
        rx->next_offset = 0U;
        rx->expected_seq = 1U;
        rx->state = OTA_STATE_RECEIVING;
        return OTA_OK;
    }

    if (rx->state != OTA_STATE_RECEIVING) {
        return OTA_ERR_STATE;
    }

    if (type == OTA_MSG_DATA) {
        if (seq != rx->expected_seq || offset != rx->next_offset ||
            len == 0U || len > OTA_CHUNK_MAX ||
            offset + len > rx->manifest.image_size) {
            /* Не тот кусок: состояние не ломаем, отправитель повторит
             * с next_offset из ACK. Докачка после сброса питания этим
             * учебным протоколом не обещается. */
            return OTA_ERR_OFFSET;
        }
        if (!rx->ops.write_chunk(rx->ops.ctx, rx->target_slot, offset,
                                 payload, len)) {
            return fail(rx, OTA_ERR_FLASH);
        }
        rx->next_offset += len;
        rx->expected_seq++;
        return OTA_OK;
    }

    if (type == OTA_MSG_FINISH) {
        if (len != 0U || rx->next_offset != rx->manifest.image_size) {
            return OTA_ERR_OFFSET;
        }
        /* Проверка читает образ обратно из Flash ровно на image_size,
         * а не весь слот со стёртой областью 0xFF. */
        if (!rx->ops.verify_image(rx->ops.ctx, rx->target_slot,
                                  &rx->manifest)) {
            return fail(rx, OTA_ERR_VERIFY);
        }
        if (!rx->ops.stage_pending(rx->ops.ctx, rx->target_slot,
                                   &rx->manifest)) {
            return fail(rx, OTA_ERR_FLASH);
        }
        rx->state = OTA_STATE_DONE;
        return OTA_OK;
    }

    return OTA_ERR_FRAME;
}

size_t ota_build_ack(uint8_t *out, size_t out_cap, uint16_t seq,
                     ota_status_t status, uint32_t next_offset)
{
    if (out_cap < OTA_FRAME_HEADER_SIZE + 5U) {
        return 0U;
    }
    out[0] = 'O';
    out[1] = 'T';
    out[2] = OTA_MSG_ACK;
    out[3] = (uint8_t)seq;
    out[4] = (uint8_t)(seq >> 8);
    out[5] = (uint8_t)next_offset;
    out[6] = (uint8_t)(next_offset >> 8);
    out[7] = (uint8_t)(next_offset >> 16);
    out[8] = (uint8_t)(next_offset >> 24);
    out[9] = 5U;
    out[10] = 0U;
    out[13] = (uint8_t)status;
    out[14] = (uint8_t)next_offset;
    out[15] = (uint8_t)(next_offset >> 8);
    out[16] = (uint8_t)(next_offset >> 16);
    out[17] = (uint8_t)(next_offset >> 24);
    uint16_t crc = crc16_update(ota_crc16(&out[2], 9U), &out[13], 5U);
    out[11] = (uint8_t)crc;
    out[12] = (uint8_t)(crc >> 8);
    return OTA_FRAME_HEADER_SIZE + 5U;
}
