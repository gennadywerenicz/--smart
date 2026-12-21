/* Реализация протокола. Чистый C, без ESP-IDF: тестируется на хосте. */
#include "rc_protocol.h"
#include <string.h>

uint16_t rc_crc16(const uint8_t *data, size_t len)
{
    uint16_t crc = 0xFFFF;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (int b = 0; b < 8; b++)
            crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
    return crc;
}

static void put_u16(uint8_t *p, uint16_t v) { p[0] = v & 0xFF; p[1] = v >> 8; }
static void put_u32(uint8_t *p, uint32_t v) { put_u16(p, v & 0xFFFF); put_u16(p + 2, v >> 16); }
static uint16_t get_u16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t get_u32(const uint8_t *p) { return get_u16(p) | ((uint32_t)get_u16(p + 2) << 16); }

size_t rc_frame_encode(const rc_frame_t *f, uint8_t *out, size_t out_cap)
{
    if (!f || !out || f->payload_len > RC_MAX_PAYLOAD) return 0;
    size_t total = RC_HEADER_SIZE + f->payload_len + 2;
    if (out_cap < total) return 0;
    out[0] = 'R'; out[1] = 'C'; out[2] = RC_PROTO_VER; out[3] = f->type;
    put_u32(out + 4, f->pair_id);
    out[8] = f->src; out[9] = f->dst;
    put_u16(out + 10, f->seq);
    out[12] = f->hop; out[13] = f->payload_len;
    memcpy(out + RC_HEADER_SIZE, f->payload, f->payload_len);
    put_u16(out + RC_HEADER_SIZE + f->payload_len,
            rc_crc16(out, RC_HEADER_SIZE + f->payload_len));
    return total;
}

bool rc_frame_decode(const uint8_t *buf, size_t len, rc_frame_t *out)
{
    if (!buf || !out || len < RC_HEADER_SIZE + 2) return false;
    if (buf[0] != 'R' || buf[1] != 'C' || buf[2] != RC_PROTO_VER) return false;
    uint8_t plen = buf[13];
    if (plen > RC_MAX_PAYLOAD || len != (size_t)RC_HEADER_SIZE + plen + 2) return false;
    if (get_u16(buf + RC_HEADER_SIZE + plen) != rc_crc16(buf, RC_HEADER_SIZE + plen))
        return false;
    memset(out, 0, sizeof(*out));
    out->type = buf[3];
    out->pair_id = get_u32(buf + 4);
    out->src = buf[8]; out->dst = buf[9];
    out->seq = get_u16(buf + 10);
    out->hop = buf[12];
    out->payload_len = plen;
    memcpy(out->payload, buf + RC_HEADER_SIZE, plen);
    return true;
}

static uint16_t clamp_ch(uint16_t v)
{
    if (v < RC_CH_MIN) return RC_CH_MIN;
    if (v > RC_CH_MAX) return RC_CH_MAX;
    return v;
}

size_t rc_control_build(rc_frame_t *f, uint32_t pair, uint8_t src, uint16_t seq,
                        const uint16_t *ch, uint8_t n)
{
    if (!f || !ch || n == 0 || n > RC_MAX_CHANNELS) return 0;
    memset(f, 0, sizeof(*f));
    f->type = RC_MSG_CONTROL; f->pair_id = pair;
    f->src = src; f->dst = RC_ADDR_RX; f->seq = seq;
    f->payload[0] = n;
    for (uint8_t i = 0; i < n; i++) put_u16(f->payload + 1 + i * 2, clamp_ch(ch[i]));
    f->payload_len = (uint8_t)(1 + n * 2);
    return f->payload_len;
}

bool rc_control_parse(const rc_frame_t *f, uint16_t *ch, uint8_t cap, uint8_t *n_out)
{
    if (!f || f->type != RC_MSG_CONTROL || f->payload_len < 1) return false;
    uint8_t n = f->payload[0];
    if (n == 0 || n > RC_MAX_CHANNELS || f->payload_len != 1 + n * 2) return false;
    uint8_t take = n < cap ? n : cap;
    for (uint8_t i = 0; i < take; i++)
        ch[i] = clamp_ch(get_u16(f->payload + 1 + i * 2));
    if (n_out) *n_out = n;
    return true;
}

bool rc_tlm_add(rc_frame_t *f, uint8_t tag, const void *val, uint8_t len)
{
    if (!f || !val || f->payload_len + 2 + len > RC_MAX_PAYLOAD) return false;
    f->payload[f->payload_len++] = tag;
    f->payload[f->payload_len++] = len;
    memcpy(f->payload + f->payload_len, val, len);
    f->payload_len = (uint8_t)(f->payload_len + len);
    return true;
}
bool rc_tlm_add_u16(rc_frame_t *f, uint8_t tag, uint16_t v)
{ uint8_t b[2]; put_u16(b, v); return rc_tlm_add(f, tag, b, 2); }
bool rc_tlm_add_u32(rc_frame_t *f, uint8_t tag, uint32_t v)
{ uint8_t b[4]; put_u32(b, v); return rc_tlm_add(f, tag, b, 4); }
bool rc_tlm_add_i8(rc_frame_t *f, uint8_t tag, int8_t v)
{ return rc_tlm_add(f, tag, &v, 1); }
bool rc_tlm_add_u8(rc_frame_t *f, uint8_t tag, uint8_t v)
{ return rc_tlm_add(f, tag, &v, 1); }

bool rc_tlm_get(const rc_frame_t *f, uint8_t tag, const uint8_t **val, uint8_t *len)
{
    if (!f || f->type != RC_MSG_TELEMETRY) return false;
    size_t i = 0;
    while (i + 2 <= f->payload_len) {
        uint8_t t = f->payload[i], l = f->payload[i + 1];
        if (i + 2 + l > f->payload_len) return false;   /* битый TLV */
        if (t == tag) { *val = f->payload + i + 2; *len = l; return true; }
        i += 2 + l;
    }
    return false;
}
bool rc_tlm_get_u16(const rc_frame_t *f, uint8_t tag, uint16_t *v)
{ const uint8_t *p; uint8_t l; if (!rc_tlm_get(f, tag, &p, &l) || l != 2) return false; *v = get_u16(p); return true; }
bool rc_tlm_get_i8(const rc_frame_t *f, uint8_t tag, int8_t *v)
{ const uint8_t *p; uint8_t l; if (!rc_tlm_get(f, tag, &p, &l) || l != 1) return false; *v = (int8_t)p[0]; return true; }
bool rc_tlm_get_u8(const rc_frame_t *f, uint8_t tag, uint8_t *v)
{ const uint8_t *p; uint8_t l; if (!rc_tlm_get(f, tag, &p, &l) || l != 1) return false; *v = p[0]; return true; }
bool rc_tlm_get_u32(const rc_frame_t *f, uint8_t tag, uint32_t *v)
{ const uint8_t *p; uint8_t l; if (!rc_tlm_get(f, tag, &p, &l) || l != 4) return false; *v = get_u32(p); return true; }
