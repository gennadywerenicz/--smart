/* dozimetr.c - математика дозиметра. См. dozimetr.h.
 * Идея: Геннадий Веренич · Реализация: Muse
 */
#include "dozimetr.h"
#include <math.h>
#include <string.h>

void doz_init(doz_t *d, float usv_per_cpm)
{
    memset(d, 0, sizeof(*d));
    d->usv_per_cpm = (usv_per_cpm > 0.0f) ? usv_per_cpm
                                            : DOZ_USV_PER_CPM_DEFAULT;
    d->level = DOZ_OK;
    d->hv_ok = false; /* пока прошивка не подтвердит 400 В - не верим */
}

float doz_deadtime_correct_cps(float observed_cps)
{
    float x = observed_cps * DOZ_DEAD_TIME_S;
    if (x >= 0.9f) {
        /* Трубка почти парализована: наблюдаемая скорость перестаёт
         * расти и может даже падать при росте фона. Возвращаем
         * заведомо большое значение, уровень уйдёт в SATURATED. */
        return observed_cps / 0.1f;
    }
    return observed_cps / (1.0f - x);
}

/* Сколько последних секунд и импульсов берём для показания.
 * Идём от самой свежей секунды назад, пока не наберём 100
 * импульсов или не кончится окно. Минимум 5 секунд, чтобы
 * одиночный всплеск не дёргал цифру. */
static void window_stats(const doz_t *d, uint32_t *counts, int *seconds)
{
    uint32_t sum = 0;
    int secs = 0;
    for (int i = 0; i < d->filled; i++) {
        int idx = (d->head - 1 - i) % DOZ_WINDOW_S;
        if (idx < 0) idx += DOZ_WINDOW_S;
        sum += d->sec_counts[idx];
        secs++;
        if (secs >= 5 && sum >= 100) break;
    }
    *counts = sum;
    *seconds = secs;
}

float doz_cpm(const doz_t *d)
{
    uint32_t counts;
    int secs;
    window_stats(d, &counts, &secs);
    if (secs == 0) return 0.0f;
    float observed_cps = (float)counts / (float)secs;
    return doz_deadtime_correct_cps(observed_cps) * 60.0f;
}

float doz_usv_h(const doz_t *d)
{
    return doz_cpm(d) * d->usv_per_cpm;
}

float doz_rel_error(const doz_t *d)
{
    uint32_t counts;
    int secs;
    window_stats(d, &counts, &secs);
    if (counts == 0) return 1.0f; /* импульсов нет - ошибка 100% */
    /* Пуассон: sigma(N) = sqrt(N), относительная = 1/sqrt(N). */
    return 1.0f / sqrtf((float)counts);
}

static doz_level_t level_from_usv(float usv_h, float cps_observed)
{
    if (cps_observed >= DOZ_SATURATION_CPS) return DOZ_SATURATED;
    if (usv_h >= DOZ_LEVEL_SEVERE_USV_H)   return DOZ_SEVERE;
    if (usv_h >= DOZ_LEVEL_DANGER_USV_H)   return DOZ_DANGER;
    if (usv_h >= DOZ_LEVEL_WARNING_USV_H)  return DOZ_WARNING;
    if (usv_h >= DOZ_LEVEL_ELEVATED_USV_H) return DOZ_ELEVATED;
    return DOZ_OK;
}

void doz_tick_1s(doz_t *d, uint32_t counts_this_second)
{
    d->sec_counts[d->head] = counts_this_second;
    d->head = (d->head + 1) % DOZ_WINDOW_S;
    if (d->filled < DOZ_WINDOW_S) d->filled++;
    d->total_counts += counts_this_second;
    d->uptime_s++;

    /* Доза копится по секундам из мгновенной скорости, а не из
     * сглаженного показания: иначе короткий всплеск размажется. */
    float cps = doz_deadtime_correct_cps((float)counts_this_second);
    d->dose_usv += (double)(cps * 60.0f * d->usv_per_cpm) / 3600.0;

    /* Уровень с гистерезисом: вверх переключаемся сразу по порогу,
     * вниз - только когда упали на 20% ниже порога текущего уровня.
     * Насыщение гистерезиса не имеет: это авария измерения. */
    float usv = doz_usv_h(d);
    doz_level_t raw = level_from_usv(usv, (float)counts_this_second);
    if (raw == DOZ_SATURATED || raw > d->level) {
        d->level = raw;
    } else if (raw < d->level) {
        static const float thr[] = {
            0.0f,
            DOZ_LEVEL_ELEVATED_USV_H,
            DOZ_LEVEL_WARNING_USV_H,
            DOZ_LEVEL_DANGER_USV_H,
            DOZ_LEVEL_SEVERE_USV_H,
            0.0f
        };
        if (usv < thr[d->level] * 0.8f) d->level = raw;
    }
}

doz_level_t doz_level(const doz_t *d) { return d->level; }
double doz_dose_usv(const doz_t *d)   { return d->dose_usv; }

const char *doz_level_name(doz_level_t level)
{
    switch (level) {
    case DOZ_OK:        return "фон в норме";
    case DOZ_ELEVATED:  return "фон повышен";
    case DOZ_WARNING:   return "ПРЕДУПРЕЖДЕНИЕ";
    case DOZ_DANGER:    return "ОПАСНО";
    case DOZ_SEVERE:    return "ОЧЕНЬ ОПАСНО";
    case DOZ_SATURATED: return "НАСЫЩЕНИЕ ТРУБКИ";
    }
    return "?";
}
