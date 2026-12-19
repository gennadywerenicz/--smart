/* Реализация общей логики. См. kirpich_logic.h. */
#include "kirpich_logic.h"
#include <math.h>

float dew_point_c(float air_temp_c, float air_rh_pct)
{
    /* Формула Магнуса: a=17.27, b=237.7 для диапазона теплицы. */
    if (air_rh_pct < 1.0f) air_rh_pct = 1.0f;
    if (air_rh_pct > 100.0f) air_rh_pct = 100.0f;
    const float a = 17.27f, b = 237.7f;
    float alpha = logf(air_rh_pct / 100.0f) + a * air_temp_c / (b + air_temp_c);
    return b * alpha / (a - alpha);
}

static alert_t make_alert(alert_level_t lvl, alert_kind_t kind,
                          float v, float lo, float hi)
{
    alert_t a = { lvl, kind, v, lo, hi };
    return a;
}

alert_t evaluate_measurement(culture_t culture, const measurement_t *m,
                             uint32_t overwater_hold_s)
{
    const culture_norm_t *n = &CULTURE_NORMS[culture];

    /* Опасности первыми: они важнее норм культуры. Каждый канал
     * оценивается только если его датчик ответил (valid_mask). */
    if ((m->valid_mask & MEAS_VALID_AIR) && m->air_temp_c < 2.0f)
        return make_alert(ALERT_RED, ALERT_FROST, m->air_temp_c, 2.0f, 0);
    if ((m->valid_mask & MEAS_VALID_AIR) && m->air_temp_c > 35.0f)
        return make_alert(ALERT_RED, ALERT_HEAT, m->air_temp_c, 0, 35.0f);
    if ((m->valid_mask & MEAS_VALID_MOISTURE) && m->soil_moist_pct > 90.0f && overwater_hold_s >= 6u * 3600u)
        return make_alert(ALERT_RED, ALERT_OVERWATER, m->soil_moist_pct, 0, 90.0f);
    if ((m->valid_mask & MEAS_VALID_MOISTURE) && m->soil_moist_pct < n->moist_min - 10.0f)
        return make_alert(ALERT_RED, ALERT_DRY, m->soil_moist_pct,
                          n->moist_min, n->moist_max);

    /* pH только если прислал pH-врач. Дозу подкисления не советуем:
     * без объёма и почвы это вредный совет, только факт и норма. */
    if (m->ph_valid) {
        if (m->ph < n->ph_min)
            return make_alert(ALERT_RED, ALERT_PH_LOW, m->ph, n->ph_min, n->ph_max);
        if (m->ph > n->ph_max)
            return make_alert(ALERT_RED, ALERT_PH_HIGH, m->ph, n->ph_min, n->ph_max);
    }

    if ((m->valid_mask & MEAS_VALID_MOISTURE) && m->soil_moist_pct < n->moist_min)
        return make_alert(ALERT_YELLOW, ALERT_MOIST_LOW, m->soil_moist_pct,
                          n->moist_min, n->moist_max);
    if ((m->valid_mask & MEAS_VALID_MOISTURE) && m->soil_moist_pct > n->moist_max)
        return make_alert(ALERT_YELLOW, ALERT_MOIST_HIGH, m->soil_moist_pct,
                          n->moist_min, n->moist_max);
    if ((m->valid_mask & MEAS_VALID_SOIL_TEMP) && m->soil_temp_c < n->temp_min)
        return make_alert(ALERT_YELLOW, ALERT_TEMP_LOW, m->soil_temp_c,
                          n->temp_min, n->temp_max);
    if ((m->valid_mask & MEAS_VALID_SOIL_TEMP) && m->soil_temp_c > n->temp_max)
        return make_alert(ALERT_YELLOW, ALERT_TEMP_HIGH, m->soil_temp_c,
                          n->temp_min, n->temp_max);

    /* Роса: точка росы в пределах 1.5 °C от температуры воздуха
     * и высокая влажность — лист мокрый, риск грибка. */
    float dp = (m->valid_mask & MEAS_VALID_AIR)
                   ? dew_point_c(m->air_temp_c, m->air_rh_pct) : 0.0f;
    if ((m->valid_mask & MEAS_VALID_AIR) && m->air_rh_pct > 90.0f &&
        (m->air_temp_c - dp) < 1.5f)
        return make_alert(ALERT_YELLOW, ALERT_DEW_RISK, dp, 0, 0);

    return make_alert(ALERT_GREEN, ALERT_NONE, 0, 0, 0);
}

bool alert_should_send(alert_state_t *st, const alert_t *a, uint32_t now_s)
{
    if (a->level == ALERT_GREEN) return false;
    if (a->level == ALERT_RED) {
        uint32_t last = st->last_red_at[a->kind];
        if (last != 0 && (now_s - last) < 12u * 3600u) return false;
        st->last_red_at[a->kind] = now_s;
        return true;
    }
    /* Жёлтый: одно сообщение в сутки на кирпич. */
    uint32_t day = now_s / 86400u;
    if (st->last_yellow_day == day && day != 0) return false;
    st->last_yellow_day = day;
    return true;
}

float ph_from_raw(const ph_cal_t *cal, float raw, float solution_temp_c)
{
    if (!cal->valid) return -1.0f;
    /* Наклон по двум точкам, затем компенсация: наклон электрода
     * пропорционален абсолютной температуре раствора. */
    float slope = (7.00f - 4.01f) / (cal->raw_at_ph700 - cal->raw_at_ph401);
    float ph = 7.00f + (raw - cal->raw_at_ph700) * slope;
    float t_ratio = (cal->cal_temp_c + 273.15f) / (solution_temp_c + 273.15f);
    return 7.00f + (ph - 7.00f) * t_ratio;
}

bool measurement_plausible(const measurement_t *m)
{
    /* Проверяем только ответившие датчики. Отсутствующий датчик
     * (нет флага) пакет не роняет: в поле отвалившийся DS18B20
     * не должен глушить влажность и заморозок. */
    if ((m->valid_mask & MEAS_VALID_MOISTURE) &&
        (m->soil_moist_pct < 0.0f || m->soil_moist_pct > 100.0f)) return false;
    if ((m->valid_mask & MEAS_VALID_SOIL_TEMP) &&
        (m->soil_temp_c < -30.0f || m->soil_temp_c > 70.0f)) return false;
    if ((m->valid_mask & MEAS_VALID_AIR) &&
        (m->air_temp_c < -40.0f || m->air_temp_c > 70.0f ||
         m->air_rh_pct < 0.0f || m->air_rh_pct > 100.0f)) return false;
    if ((m->valid_mask & MEAS_VALID_BATTERY) &&
        (m->battery_v < 2.5f || m->battery_v > 5.0f)) return false;
    if (m->ph_valid && (m->ph < 0.0f || m->ph > 14.0f)) return false;
    return true;
}
