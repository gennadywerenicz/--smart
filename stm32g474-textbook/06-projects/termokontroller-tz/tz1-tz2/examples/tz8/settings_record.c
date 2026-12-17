#include "settings_record.h"
#include <string.h>

static void put_u16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}
static void put_u32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}
static uint16_t get_u16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}
static uint32_t get_u32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

uint32_t settings_crc32(const uint8_t *data, size_t len)
{
    uint32_t crc = 0xFFFFFFFFu;
    if (data == NULL) return 0;
    for (size_t i = 0; i < len; i++) {
        crc ^= data[i];
        for (int j = 0; j < 8; j++)
            crc = (crc & 1u) ? (crc >> 1) ^ 0xEDB88320u : crc >> 1;
    }
    return ~crc;
}

bool settings_validate(const settings_t *s)
{
    return s != NULL &&
           s->setpoint_x10 >= SETTINGS_SETPOINT_MIN_X10 &&
           s->setpoint_x10 <= SETTINGS_SETPOINT_MAX_X10 &&
           s->kp_x1000 >= 0 && s->kp_x1000 <= SETTINGS_KP_MAX_X1000 &&
           s->ki_x1000 >= 0 && s->ki_x1000 <= SETTINGS_KI_MAX_X1000 &&
           s->kd_x1000 >= 0 && s->kd_x1000 <= SETTINGS_KD_MAX_X1000;
}

bool settings_encode(const settings_t *s, uint8_t out[SETTINGS_RECORD_SIZE])
{
    if (!settings_validate(s) || out == NULL) return false;
    memset(out, 0, SETTINGS_RECORD_SIZE);
    memcpy(out, "TZS1", 4);
    put_u16(out + 4, SETTINGS_VERSION);
    put_u16(out + 6, SETTINGS_RECORD_SIZE);
    put_u32(out + 8, s->generation);
    put_u16(out + 12, (uint16_t)s->setpoint_x10);
    put_u32(out + 16, (uint32_t)s->kp_x1000);
    put_u32(out + 20, (uint32_t)s->ki_x1000);
    put_u32(out + 24, (uint32_t)s->kd_x1000);
    put_u32(out + 28, settings_crc32(out, 28));
    return true;
}

bool settings_decode(const uint8_t in[SETTINGS_RECORD_SIZE], settings_t *out)
{
    settings_t s;
    if (in == NULL || out == NULL) return false;
    if (memcmp(in, "TZS1", 4) != 0) return false;
    if (get_u16(in + 4) != SETTINGS_VERSION) return false;
    if (get_u16(in + 6) != SETTINGS_RECORD_SIZE) return false;
    if (get_u16(in + 14) != 0) return false;
    if (get_u32(in + 28) != settings_crc32(in, 28)) return false;
    s.generation = get_u32(in + 8);
    s.setpoint_x10 = (int16_t)get_u16(in + 12);
    s.kp_x1000 = (int32_t)get_u32(in + 16);
    s.ki_x1000 = (int32_t)get_u32(in + 20);
    s.kd_x1000 = (int32_t)get_u32(in + 24);
    if (!settings_validate(&s)) return false;
    *out = s;
    return true;
}

int settings_select_newest(const uint8_t a[SETTINGS_RECORD_SIZE],
                           const uint8_t b[SETTINGS_RECORD_SIZE],
                           settings_t *out)
{
    settings_t sa, sb;
    bool va = settings_decode(a, &sa);
    bool vb = settings_decode(b, &sb);
    if (!va && !vb) return -1;
    if (va && !vb) { if (out) *out = sa; return 0; }
    if (vb && !va) { if (out) *out = sb; return 1; }
    /* Серийное сравнение: b новее, если (int32_t)(b-a) > 0. */
    if ((int32_t)(sb.generation - sa.generation) > 0) {
        if (out) *out = sb;
        return 1;
    }
    if (out) *out = sa;
    return 0;
}
