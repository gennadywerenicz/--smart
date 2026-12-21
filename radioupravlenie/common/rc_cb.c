/* Реализация rc_cb.h. Чистый C. */
#include "rc_cb.h"
#include <string.h>

#define RC_CB_VER 1

static void put_u16(uint8_t *p, uint16_t v) { p[0] = v & 0xFF; p[1] = v >> 8; }
static void put_u32(uint8_t *p, uint32_t v) { put_u16(p, v & 0xFFFF); put_u16(p + 2, v >> 16); }
static uint16_t get_u16(const uint8_t *p) { return (uint16_t)(p[0] | (p[1] << 8)); }
static uint32_t get_u32(const uint8_t *p) { return get_u16(p) | ((uint32_t)get_u16(p + 2) << 16); }

size_t rc_cb_encode(const rc_cb_frame_t *f, uint8_t *out, size_t out_cap)
{
    if (!f || !out || out_cap < RC_CB_FRAME_SIZE) return 0;
    if (f->type < RC_CB_CONTROL || f->type > RC_CB_HEARTBEAT) return 0;
    out[0] = (uint8_t)((RC_CB_VER << 4) | f->type);
    put_u32(out + 1, f->pair_id);
    out[5] = f->src;
    put_u16(out + 6, f->seq);
    put_u16(out + 8, f->mask);
    put_u16(out + 10, f->aux);
    put_u16(out + 12, rc_crc16(out, 12));
    return RC_CB_FRAME_SIZE;
}

bool rc_cb_decode(const uint8_t *buf, size_t len, rc_cb_frame_t *out)
{
    if (!buf || !out || len != RC_CB_FRAME_SIZE) return false;
    if ((buf[0] >> 4) != RC_CB_VER) return false;
    uint8_t type = buf[0] & 0x0F;
    if (type < RC_CB_CONTROL || type > RC_CB_HEARTBEAT) return false;
    if (get_u16(buf + 12) != rc_crc16(buf, 12)) return false;
    memset(out, 0, sizeof(*out));
    out->type = type;
    out->pair_id = get_u32(buf + 1);
    out->src = buf[5];
    out->seq = get_u16(buf + 6);
    out->mask = get_u16(buf + 8);
    out->aux = get_u16(buf + 10);
    return true;
}

uint16_t rc_cb_mask_from_channels(const uint16_t *ch, uint8_t n)
{
    uint16_t mask = 0;
    if (!ch) return 0;
    if (n > RC_CB_CHANNELS) n = RC_CB_CHANNELS;
    for (uint8_t i = 0; i < n; i++)
        if (ch[i] > RC_CH_NEUTRAL) mask |= (uint16_t)(1u << i);
    return mask;
}

void rc_cb_channels_from_mask(uint16_t mask, uint16_t *ch, uint8_t cap)
{
    if (!ch) return;
    for (uint8_t i = 0; i < cap; i++)
        ch[i] = (i < RC_CB_CHANNELS && (mask & (1u << i))) ? RC_CH_MAX : RC_CH_MIN;
}

bool rc_cb_from_control(const rc_frame_t *full, rc_cb_frame_t *cb, bool ack_req)
{
    if (!full || !cb || full->type != RC_MSG_CONTROL) return false;
    uint16_t ch[RC_MAX_CHANNELS];
    uint8_t n = 0;
    if (!rc_control_parse(full, ch, RC_MAX_CHANNELS, &n)) return false;
    memset(cb, 0, sizeof(*cb));
    cb->type = RC_CB_CONTROL;
    cb->pair_id = full->pair_id;
    cb->src = full->src;
    cb->seq = full->seq;
    cb->mask = rc_cb_mask_from_channels(ch, n);
    cb->aux = ack_req ? RC_CB_FLAG_ACK_REQ : 0;
    return true;
}

bool rc_cb_to_control(const rc_cb_frame_t *cb, rc_frame_t *full)
{
    if (!cb || !full || cb->type != RC_CB_CONTROL) return false;
    uint16_t ch[RC_CB_CHANNELS];
    rc_cb_channels_from_mask(cb->mask, ch, RC_CB_CHANNELS);
    /* rc_control_build ставит dst=RX и payload; seq/pair сохраняем как были,
     * чтобы dedup и свежесть у приёмника работали как в ESP-NOW ветке. */
    return rc_control_build(full, cb->pair_id, cb->src, cb->seq,
                            ch, RC_CB_CHANNELS) != 0;
}

bool rc_cb_from_telemetry(const rc_frame_t *full, rc_cb_frame_t *cb)
{
    if (!full || !cb || full->type != RC_MSG_TELEMETRY) return false;
    memset(cb, 0, sizeof(*cb));
    cb->type = RC_CB_TELEMETRY;
    cb->pair_id = full->pair_id;
    cb->src = full->src;
    cb->seq = full->seq;
    uint32_t inputs = 0;
    if (rc_tlm_get_u32(full, RC_TLM_RX_INPUTS, &inputs))
        cb->mask = (uint16_t)(inputs & 0xFFFF);
    uint16_t batt = 0;
    if (rc_tlm_get_u16(full, RC_TLM_BATT_MV, &batt))
        cb->aux = batt;
    return true;
}

bool rc_cb_to_telemetry(const rc_cb_frame_t *cb, rc_frame_t *full)
{
    if (!cb || !full) return false;
    if (cb->type != RC_CB_TELEMETRY && cb->type != RC_CB_ACK) return false;
    memset(full, 0, sizeof(*full));
    full->type = RC_MSG_TELEMETRY;
    full->pair_id = cb->pair_id;
    full->src = cb->src;
    full->dst = RC_ADDR_TX;
    full->seq = cb->seq;
    if (cb->aux) rc_tlm_add_u16(full, RC_TLM_BATT_MV, cb->aux);
    rc_tlm_add_u32(full, RC_TLM_RX_INPUTS, cb->mask);
    return true;
}
