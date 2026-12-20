#include "modbus_rtu.h"
#include <string.h>

#define MB_FUNC_READ_HOLDING 0x03U
#define MB_FUNC_WRITE_SINGLE 0x06U
#define MB_FUNC_WRITE_MULTI  0x10U
#define MB_EX_ILLEGAL_FUNCTION 0x01U
#define MB_EX_ILLEGAL_ADDRESS  0x02U
#define MB_EX_ILLEGAL_VALUE    0x03U

static uint16_t get_u16(const uint8_t *p) {
    return (uint16_t)(((uint16_t)p[0] << 8) | p[1]);
}
static void put_u16(uint8_t *p, uint16_t v) {
    p[0] = (uint8_t)(v >> 8);
    p[1] = (uint8_t)v;
}
static bool writable(uint16_t addr) {
    return addr == MB_REG_SETPOINT_X10 || addr == MB_REG_MODE ||
           addr == MB_REG_MAN_HEATER || addr == MB_REG_MAN_FAN;
}
static bool value_ok(uint16_t addr, uint16_t v) {
    switch (addr) {
    case MB_REG_SETPOINT_X10: {
        int16_t sp = (int16_t)v;
        return sp >= MB_SETPOINT_MIN_X10 && sp <= MB_SETPOINT_MAX_X10;
    }
    case MB_REG_MODE: return v <= 1U;
    case MB_REG_MAN_HEATER:
    case MB_REG_MAN_FAN: return v <= MB_PERMILLE_MAX;
    default: return false;
    }
}

bool modbus_init(modbus_t *s, uint8_t slave_addr, int16_t setpoint_x10) {
    if (s == NULL || slave_addr == 0U || slave_addr > 247U ||
        setpoint_x10 < MB_SETPOINT_MIN_X10 ||
        setpoint_x10 > MB_SETPOINT_MAX_X10) return false;
    memset(s, 0, sizeof(*s));
    s->slave_addr = slave_addr;
    s->regs[MB_REG_SETPOINT_X10] = (uint16_t)setpoint_x10;
    return true;
}

void modbus_update_telemetry(modbus_t *s, const mb_telemetry_t *t) {
    if (s == NULL || t == NULL) return;
    s->regs[MB_REG_TEMP_X10] = (uint16_t)t->temp_x10;
    s->regs[MB_REG_HEATER_PERMILLE] =
        t->heater_permille > MB_PERMILLE_MAX ? MB_PERMILLE_MAX : t->heater_permille;
    s->regs[MB_REG_FAN_PERMILLE] =
        t->fan_permille > MB_PERMILLE_MAX ? MB_PERMILLE_MAX : t->fan_permille;
    s->regs[MB_REG_FAULT] = (uint16_t)t->fault;
}

uint16_t modbus_crc16(const uint8_t *data, size_t len) {
    uint16_t crc = 0xFFFFU;
    if (data == NULL) return crc;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8U; bit++)
            crc = (crc & 1U) ? (uint16_t)((crc >> 1) ^ 0xA001U)
                             : (uint16_t)(crc >> 1);
    }
    return crc;
}

static size_t finish(uint8_t *resp, size_t len) {
    uint16_t crc = modbus_crc16(resp, len);
    resp[len++] = (uint8_t)crc;       /* CRC младшим байтом первым */
    resp[len++] = (uint8_t)(crc >> 8);
    return len;
}
static bool exception_resp(uint8_t addr, uint8_t func, uint8_t code,
                           uint8_t *resp, size_t cap, size_t *resp_len) {
    if (cap < 5U) return false;
    resp[0] = addr;
    resp[1] = (uint8_t)(func | 0x80U);
    resp[2] = code;
    *resp_len = finish(resp, 3U);
    return true;
}

/* Проверка и применение записи как одной транзакции. candidate сначала
   собирается полностью; при любой ошибке s не меняется. */
static uint8_t apply_write(modbus_t *s, uint16_t start,
                           const uint16_t *values, uint16_t count,
                           mb_events_t *events) {
    if (count == 0U || start >= MB_REG_COUNT ||
        count > MB_REG_COUNT - start) return MB_EX_ILLEGAL_ADDRESS;
    uint16_t candidate[MB_REG_COUNT];
    memcpy(candidate, s->regs, sizeof(candidate));
    for (uint16_t i = 0; i < count; i++) {
        uint16_t addr = (uint16_t)(start + i);
        if (!writable(addr)) return MB_EX_ILLEGAL_ADDRESS;
        if (!value_ok(addr, values[i])) return MB_EX_ILLEGAL_VALUE;
        candidate[addr] = values[i];
    }
    /* Нагреватель и вентилятор не должны бороться даже по команде сети. */
    if (candidate[MB_REG_MAN_HEATER] != 0U &&
        candidate[MB_REG_MAN_FAN] != 0U) return MB_EX_ILLEGAL_VALUE;

    bool changed = memcmp(candidate, s->regs, sizeof(candidate)) != 0;
    if (events != NULL) {
        events->setpoint_changed =
            candidate[MB_REG_SETPOINT_X10] != s->regs[MB_REG_SETPOINT_X10];
        events->manual_changed =
            candidate[MB_REG_MODE] != s->regs[MB_REG_MODE] ||
            candidate[MB_REG_MAN_HEATER] != s->regs[MB_REG_MAN_HEATER] ||
            candidate[MB_REG_MAN_FAN] != s->regs[MB_REG_MAN_FAN];
        events->command_changed = changed;
    }
    memcpy(s->regs, candidate, sizeof(candidate));
    if (changed) s->command_generation++;
    return 0U;
}

bool modbus_process_frame(modbus_t *s, const uint8_t *req, size_t req_len,
                          uint8_t *resp, size_t resp_cap, size_t *resp_len,
                          mb_events_t *events) {
    if (resp_len != NULL) *resp_len = 0U;
    if (events != NULL) memset(events, 0, sizeof(*events));
    if (s == NULL || req == NULL || resp == NULL || resp_len == NULL ||
        req_len < 4U) return false;
    bool broadcast = req[0] == 0U;
    if (!broadcast && req[0] != s->slave_addr) return false;
    uint16_t crc_rx = (uint16_t)(req[req_len - 2U] |
                                 ((uint16_t)req[req_len - 1U] << 8));
    if (crc_rx != modbus_crc16(req, req_len - 2U)) return false;

    uint8_t func = req[1];
    if (func == MB_FUNC_READ_HOLDING) {
        if (broadcast) return false; /* broadcast читают молча: ответа нет */
        if (req_len != 8U)
            return exception_resp(req[0], func, MB_EX_ILLEGAL_VALUE,
                                  resp, resp_cap, resp_len);
        uint16_t start = get_u16(&req[2]);
        uint16_t count = get_u16(&req[4]);
        if (count == 0U || count > 125U)
            return exception_resp(req[0], func, MB_EX_ILLEGAL_VALUE,
                                  resp, resp_cap, resp_len);
        if (start >= MB_REG_COUNT || count > MB_REG_COUNT - start)
            return exception_resp(req[0], func, MB_EX_ILLEGAL_ADDRESS,
                                  resp, resp_cap, resp_len);
        size_t need = 5U + (size_t)count * 2U;
        if (resp_cap < need) return false;
        resp[0] = req[0]; resp[1] = func; resp[2] = (uint8_t)(count * 2U);
        for (uint16_t i = 0; i < count; i++)
            put_u16(&resp[3U + (size_t)i * 2U], s->regs[start + i]);
        *resp_len = finish(resp, 3U + (size_t)count * 2U);
        return true;
    }

    if (func == MB_FUNC_WRITE_SINGLE) {
        if (req_len != 8U) {
            if (broadcast) return false;
            return exception_resp(req[0], func, MB_EX_ILLEGAL_VALUE,
                                  resp, resp_cap, resp_len);
        }
        uint16_t value = get_u16(&req[4]);
        uint8_t ex = apply_write(s, get_u16(&req[2]), &value, 1U, events);
        if (broadcast) return false;
        if (ex != 0U)
            return exception_resp(req[0], func, ex, resp, resp_cap, resp_len);
        if (resp_cap < 8U) return false;
        memcpy(resp, req, 6U); /* эхо адреса, функции, регистра и значения */
        *resp_len = finish(resp, 6U);
        return true;
    }

    if (func == MB_FUNC_WRITE_MULTI) {
        if (req_len < 9U) {
            if (broadcast) return false;
            return exception_resp(req[0], func, MB_EX_ILLEGAL_VALUE,
                                  resp, resp_cap, resp_len);
        }
        uint16_t start = get_u16(&req[2]);
        uint16_t count = get_u16(&req[4]);
        uint8_t byte_count = req[6];
        if (count == 0U || count > 123U || byte_count != count * 2U ||
            req_len != 9U + (size_t)byte_count) {
            if (broadcast) return false;
            return exception_resp(req[0], func, MB_EX_ILLEGAL_VALUE,
                                  resp, resp_cap, resp_len);
        }
        uint16_t values[MB_REG_COUNT];
        if (count > MB_REG_COUNT) { /* карта мала: адресная ошибка ниже */
            if (broadcast) return false;
            return exception_resp(req[0], func, MB_EX_ILLEGAL_ADDRESS,
                                  resp, resp_cap, resp_len);
        }
        for (uint16_t i = 0; i < count; i++)
            values[i] = get_u16(&req[7U + (size_t)i * 2U]);
        uint8_t ex = apply_write(s, start, values, count, events);
        if (broadcast) return false;
        if (ex != 0U)
            return exception_resp(req[0], func, ex, resp, resp_cap, resp_len);
        if (resp_cap < 8U) return false;
        resp[0] = req[0]; resp[1] = func;
        put_u16(&resp[2], start); put_u16(&resp[4], count);
        *resp_len = finish(resp, 6U);
        return true;
    }

    if (broadcast) return false;
    return exception_resp(req[0], func, MB_EX_ILLEGAL_FUNCTION,
                          resp, resp_cap, resp_len);
}

bool modbus_timing(uint32_t baud, uint8_t bits_per_char, mb_timing_t *out) {
    if (baud == 0U || bits_per_char < 10U || bits_per_char > 12U ||
        out == NULL) return false;
    if (baud > 19200U) {
        out->t15_us = 750U;
        out->t35_us = 1750U;
        return true;
    }
    uint64_t den = (uint64_t)baud * 2U;
    out->t15_us = (uint32_t)(((uint64_t)bits_per_char * 3000000U + den - 1U) / den);
    out->t35_us = (uint32_t)(((uint64_t)bits_per_char * 7000000U + den - 1U) / den);
    return true;
}
