#include "perimetr_protocol.h"

#include <string.h>

uint16_t perimetr_crc16(const uint8_t *data, size_t len)
{
    /* CRC-16/CCITT-FALSE: полином 0x1021, начальное значение 0xFFFF. */
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int bit = 0; bit < 8; bit++) {
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021)
                                 : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

uint32_t perimetr_crc32(const uint8_t *data, size_t len)
{
    /* Обычный CRC32 (как в ZIP/PNG), считается по битам:
     * фото в сотни килобайт на S3 это переживёт, а код прозрачен. */
    uint32_t crc = 0xFFFFFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int bit = 0; bit < 8; bit++) {
            crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320 : crc >> 1;
        }
    }
    return crc ^ 0xFFFFFFFF;
}

size_t perimetr_packet_build(perimetr_packet_t *out,
                             uint8_t type, uint8_t src_id, uint8_t dst_id,
                             uint16_t seq,
                             const void *payload, uint16_t payload_len)
{
    if (out == NULL || payload_len > PERIMETR_MAX_PAYLOAD) {
        return 0;
    }
    memset(out, 0, sizeof(*out));
    out->magic[0] = PERIMETR_MAGIC_0;
    out->magic[1] = PERIMETR_MAGIC_1;
    out->version = PERIMETR_PROTOCOL_VER;
    out->type = type;
    out->src_id = src_id;
    out->dst_id = dst_id;
    out->seq = seq;
    out->payload_len = payload_len;
    if (payload_len > 0 && payload != NULL) {
        memcpy(out->payload, payload, payload_len);
    }
    size_t total = PERIMETR_HEADER_SIZE + payload_len;
    out->crc16 = 0;
    out->crc16 = perimetr_crc16((const uint8_t *)out, total);
    return total;
}

bool perimetr_packet_valid(const uint8_t *data, size_t len)
{
    if (data == NULL || len < PERIMETR_HEADER_SIZE ||
        len > PERIMETR_MAX_PACKET) {
        return false;
    }
    const perimetr_packet_t *pkt = (const perimetr_packet_t *)data;
    if (pkt->magic[0] != PERIMETR_MAGIC_0 ||
        pkt->magic[1] != PERIMETR_MAGIC_1 ||
        pkt->version != PERIMETR_PROTOCOL_VER) {
        return false;
    }
    if (pkt->payload_len > PERIMETR_MAX_PAYLOAD ||
        PERIMETR_HEADER_SIZE + pkt->payload_len != len) {
        return false;
    }
    /* CRC считаем по копии заголовка с обнулённым полем crc16. */
    perimetr_packet_t copy;
    memcpy(&copy, data, len);
    uint16_t expected = copy.crc16;
    copy.crc16 = 0;
    return perimetr_crc16((const uint8_t *)&copy, len) == expected;
}

const char *perimetr_device_type_name(uint8_t device_type)
{
    switch (device_type) {
    case PERIMETR_DEV_EYE:     return "Глаз";
    case PERIMETR_DEV_GATES:   return "Ворота";
    case PERIMETR_DEV_PUMP:    return "Насос";
    case PERIMETR_DEV_HEATER:  return "ТЭН";
    case PERIMETR_DEV_LIGHT:   return "Свет";
    case PERIMETR_DEV_SENSORS: return "Датчики";
    default:                   return "Неизвестный блок";
    }
}
