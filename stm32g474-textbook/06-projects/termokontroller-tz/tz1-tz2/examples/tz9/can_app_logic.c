#include "can_app_logic.h"
#include <stddef.h>

static void put_i16(uint8_t *p, int16_t v)
{
    uint16_t u = (uint16_t)v;
    p[0] = (uint8_t)u; p[1] = (uint8_t)(u >> 8);
}
static int16_t get_i16(const uint8_t *p)
{
    return (int16_t)(uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}
static bool status_ok(can_status_t s)
{
    return s == CAN_STATUS_STOP || s == CAN_STATUS_RUN || s == CAN_STATUS_FAULT;
}

bool can_encode_data(const can_data_t *in, uint8_t out[8])
{
    if (in == NULL || out == NULL) return false;
    if (in->heater_pct > 100 || in->fan_pct > 100) return false;
    if (in->heater_pct > 0 && in->fan_pct > 0) return false; /* split-range */
    if (!status_ok(in->status)) return false;
    put_i16(out, in->temp_x10);
    put_i16(out + 2, in->setpoint_x10);
    out[4] = in->heater_pct;
    out[5] = in->fan_pct;
    out[6] = (uint8_t)in->status;
    out[7] = in->counter;
    return true;
}

bool can_decode_data(const uint8_t *data, uint8_t dlc, can_data_t *out)
{
    can_data_t v;
    if (data == NULL || out == NULL || dlc != 8) return false;
    v.temp_x10 = get_i16(data);
    v.setpoint_x10 = get_i16(data + 2);
    v.heater_pct = data[4];
    v.fan_pct = data[5];
    v.status = (can_status_t)data[6];
    v.counter = data[7];
    if (v.heater_pct > 100 || v.fan_pct > 100) return false;
    if (v.heater_pct > 0 && v.fan_pct > 0) return false;
    if (!status_ok(v.status)) return false;
    *out = v;
    return true;
}

bool can_encode_command(const can_command_t *in, uint8_t out[4])
{
    if (in == NULL || out == NULL) return false;
    if (in->cmd != CAN_CMD_STOP && in->cmd != CAN_CMD_START &&
        in->cmd != CAN_CMD_SET_SETPOINT)
        return false;
    if (in->cmd == CAN_CMD_SET_SETPOINT) {
        if (in->value_x10 < 300 || in->value_x10 > 800) return false;
    } else if (in->value_x10 != 0) {
        return false;
    }
    out[0] = (uint8_t)in->cmd;
    put_i16(out + 1, in->value_x10);
    out[3] = in->counter;
    return true;
}

bool can_decode_command(const uint8_t *data, uint8_t dlc, can_command_t *out)
{
    can_command_t v;
    if (data == NULL || out == NULL || dlc != 4) return false;
    v.cmd = (can_cmd_t)data[0];
    v.value_x10 = get_i16(data + 1);
    v.counter = data[3];
    uint8_t tmp[4];
    if (!can_encode_command(&v, tmp)) return false;
    *out = v;
    return true;
}

void can_freshness_rx(can_freshness_t *f, uint8_t counter, uint32_t now_ms)
{
    if (f == NULL) return;
    if (f->seen) {
        uint8_t delta = (uint8_t)(counter - f->last_counter);
        if (delta > 1) f->lost_frames += (uint32_t)delta - 1U;
    }
    f->seen = true;
    f->last_counter = counter;
    f->last_rx_ms = now_ms;
}

bool can_freshness_online(const can_freshness_t *f, uint32_t now_ms,
                          uint32_t timeout_ms)
{
    if (f == NULL || !f->seen) return false;
    return (uint32_t)(now_ms - f->last_rx_ms) <= timeout_ms;
}

bool can_bit_timing(uint32_t kernel_hz, uint32_t prescaler,
                    uint32_t seg1, uint32_t seg2,
                    uint32_t *rate_hz, uint32_t *sample_permille)
{
    uint64_t tq, divider;
    if (kernel_hz == 0 || prescaler == 0 || seg1 == 0 || seg2 == 0)
        return false;
    tq = 1ULL + seg1 + seg2;
    divider = (uint64_t)prescaler * tq;
    if (kernel_hz % divider != 0) return false;
    if (rate_hz) *rate_hz = (uint32_t)(kernel_hz / divider);
    if (sample_permille)
        *sample_permille = (uint32_t)((1ULL + seg1) * 1000ULL / tq);
    return true;
}
