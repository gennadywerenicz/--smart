/* См. servo_core.h. Лимиты дублируют config.py намеренно:
 * даже если Pi сошёл с ума, G474 не выведет луч выше горизонта
 * и не оставит его включённым без свежих команд.
 */
#include "servo_core.h"

#include <stdio.h>
#include <string.h>

#define X_LIMIT_DEG 25.0f
#define Y_MIN_DEG (-12.0f)
#define Y_MAX_DEG 2.0f
#define WATCHDOG_MS 300u

static uint8_t crc8(const char *data, size_t len)
{
    uint8_t crc = 0;
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint8_t)data[i];
        for (int b = 0; b < 8; b++)
            crc = (crc & 0x80u) ? (uint8_t)((crc << 1) ^ 0x07u)
                                : (uint8_t)(crc << 1);
    }
    return crc;
}

static float clampf(float v, float lo, float hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

void servo_core_init(servo_core_t *s)
{
    s->x_deg = 0.0f;
    s->y_deg = 0.0f;
    s->beam_on = false;
    s->last_valid_ms = 0;
    s->have_cmd = false;
}

bool servo_core_parse(servo_core_t *s, const char *line, uint32_t now_ms)
{
    if (line == NULL || line[0] != '$')
        return false;
    const char *star = strrchr(line, '*');
    if (star == NULL)
        return false;
    unsigned crc_given = 0;
    if (sscanf(star + 1, "%2x", &crc_given) != 1)
        return false;
    if (crc8(line + 1, (size_t)(star - (line + 1))) != (uint8_t)crc_given)
        return false;
    unsigned seq = 0;
    int x100 = 0, y100 = 0, beam = 0;
    if (sscanf(line + 1, "LH,%u,%d,%d,%d", &seq, &x100, &y100, &beam) != 4)
        return false;
    (void)seq;
    s->x_deg = clampf(x100 / 100.0f, -X_LIMIT_DEG, X_LIMIT_DEG);
    s->y_deg = clampf(y100 / 100.0f, Y_MIN_DEG, Y_MAX_DEG);
    s->beam_on = (beam == 1);
    s->last_valid_ms = now_ms;
    s->have_cmd = true;
    return true;
}

void servo_core_tick(servo_core_t *s, uint32_t now_ms)
{
    if (!s->have_cmd || (uint32_t)(now_ms - s->last_valid_ms) > WATCHDOG_MS) {
        s->beam_on = false;
        s->x_deg = 0.0f;
        s->y_deg = 0.0f;
    }
}
