#include "boot_proto.h"
#include <string.h>

static uint16_t get_u16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t get_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}
static void put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
}
static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v; p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16); p[3] = (uint8_t)(v >> 24);
}

uint16_t boot_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFFu;
    if (data == NULL) return 0;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int j = 0; j < 8; j++)
            crc = (crc & 1u) ? (uint16_t)((crc >> 1) ^ 0xA001u)
                             : (uint16_t)(crc >> 1);
    }
    return crc;
}

static uint32_t crc32_update(uint32_t crc, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int j = 0; j < 8; j++)
            crc = (crc & 1u) ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
    }
    return crc;
}
uint32_t boot_crc32(const uint8_t *data, size_t len)
{
    if (data == NULL) return 0;
    return ~crc32_update(0xFFFFFFFFu, data, len);
}

bool boot_manifest_decode(const uint8_t in[BOOT_MANIFEST_SIZE],
                          uint32_t app_capacity, uint32_t min_version,
                          boot_manifest_t *out)
{
    boot_manifest_t m;
    if (in == NULL || out == NULL) return false;
    if (memcmp(in, "TZ8U", 4) != 0) return false;
    m.image_size = get_u32(in + 4);
    m.image_crc32 = get_u32(in + 8);
    m.version = get_u32(in + 12);
    if (m.image_size < 8U || m.image_size > app_capacity) return false;
    if (m.version < min_version) return false;
    *out = m;
    return true;
}

bool boot_rx_begin(boot_rx_t *rx, const boot_manifest_t *m)
{
    if (rx == NULL || m == NULL || m->image_size < 8U) return false;
    memset(rx, 0, sizeof(*rx));
    rx->active = true;
    rx->manifest = *m;
    rx->crc_state = 0xFFFFFFFFu;
    return true;
}

boot_packet_action_t boot_rx_check_packet(const boot_rx_t *rx,
                                          const uint8_t *frame, size_t len,
                                          const uint8_t **payload,
                                          uint16_t *payload_len,
                                          uint16_t *seq)
{
    uint16_t plen, pseq;
    uint32_t offset;
    if (payload) *payload = NULL;
    if (payload_len) *payload_len = 0;
    if (seq) *seq = 0;
    if (rx == NULL || !rx->active || frame == NULL) return BOOT_PKT_REJECT;
    if (len < BOOT_PACKET_HEADER_SIZE + 1U + 2U) return BOOT_PKT_REJECT;
    if (frame[0] != 'D') return BOOT_PKT_REJECT;
    pseq = get_u16(frame + 1);
    offset = get_u32(frame + 3);
    plen = get_u16(frame + 7);
    if (seq) *seq = pseq;
    if (plen == 0 || plen > BOOT_PACKET_MAX_DATA) return BOOT_PKT_REJECT;
    if (len != BOOT_PACKET_HEADER_SIZE + plen + 2U) return BOOT_PKT_REJECT;
    if (get_u16(frame + BOOT_PACKET_HEADER_SIZE + plen) !=
        boot_crc16(frame, BOOT_PACKET_HEADER_SIZE + plen))
        return BOOT_PKT_REJECT;
    if (offset > rx->manifest.image_size ||
        plen > rx->manifest.image_size - offset)
        return BOOT_PKT_REJECT;
    /* Все куски кроме последнего кратны doubleword 8 байт: записанный
       doubleword нельзя дописать следующим пакетом. */
    if (offset + plen < rx->manifest.image_size && (plen % 8U) != 0)
        return BOOT_PKT_REJECT;
    if (offset < rx->next_offset) {
        /* Повтор уже принятого куска после потери ACK: не писать снова. */
        if (offset + plen <= rx->next_offset) return BOOT_PKT_DUPLICATE;
        return BOOT_PKT_REJECT;
    }
    if (offset != rx->next_offset || pseq != rx->next_seq)
        return BOOT_PKT_REJECT;
    if (payload) *payload = frame + BOOT_PACKET_HEADER_SIZE;
    if (payload_len) *payload_len = plen;
    return BOOT_PKT_ACCEPT;
}

bool boot_rx_commit(boot_rx_t *rx, const uint8_t *payload, uint16_t len)
{
    if (rx == NULL || !rx->active || payload == NULL || len == 0)
        return false;
    if (len > rx->manifest.image_size - rx->next_offset) return false;
    rx->crc_state = crc32_update(rx->crc_state, payload, len);
    rx->next_offset += len;
    rx->next_seq = (uint16_t)(rx->next_seq + 1U);
    return true;
}

bool boot_rx_finish_ok(const boot_rx_t *rx, const uint8_t *frame, size_t len)
{
    if (rx == NULL || !rx->active || frame == NULL) return false;
    if (len != BOOT_FINISH_SIZE || frame[0] != 'E') return false;
    if (get_u16(frame + 9) != boot_crc16(frame, 9)) return false;
    if (get_u32(frame + 1) != rx->manifest.image_size) return false;
    if (get_u32(frame + 5) != rx->manifest.image_crc32) return false;
    if (rx->next_offset != rx->manifest.image_size) return false;
    return (~rx->crc_state) == rx->manifest.image_crc32;
}

void boot_make_response(bool ack, uint16_t seq, uint32_t next_offset,
                        uint8_t out[BOOT_RESPONSE_SIZE])
{
    if (out == NULL) return;
    out[0] = ack ? BOOT_ACK : BOOT_NACK;
    put_u16(out + 1, seq);
    put_u32(out + 3, next_offset);
}
