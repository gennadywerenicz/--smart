/* Хост-тесты логики алертов, норм, точки росы и калибровки pH.
 * Сборка: gcc -I../common test_logic.c ../common/kirpich_logic.c -lm -o test_logic */
#include "kirpich_logic.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>

static measurement_t ok_cucumber(void)
{
    measurement_t m = { 1, 1, 75.0f, 24.0f, 25.0f, 70.0f, 3.9f, false, 0,
                        MEAS_VALID_MOISTURE | MEAS_VALID_SOIL_TEMP |
                        MEAS_VALID_AIR | MEAS_VALID_BATTERY };
    return m;
}

int main(void)
{
    measurement_t m = ok_cucumber();
    assert(measurement_plausible(&m));
    assert(evaluate_measurement(CULTURE_CUCUMBER, &m, 0).level == ALERT_GREEN);

    /* Заморозок и перегрев — красные сразу. */
    m.air_temp_c = 1.0f;
    alert_t a = evaluate_measurement(CULTURE_CUCUMBER, &m, 0);
    assert(a.level == ALERT_RED && a.kind == ALERT_FROST);
    m = ok_cucumber(); m.air_temp_c = 36.0f;
    a = evaluate_measurement(CULTURE_CUCUMBER, &m, 0);
    assert(a.level == ALERT_RED && a.kind == ALERT_HEAT);

    /* Сухо: ниже нормы огурца 70 на 10 и больше. */
    m = ok_cucumber(); m.soil_moist_pct = 55.0f;
    a = evaluate_measurement(CULTURE_CUCUMBER, &m, 0);
    assert(a.level == ALERT_RED && a.kind == ALERT_DRY);
    /* Чуть ниже нормы — жёлтый. */
    m.soil_moist_pct = 65.0f;
    a = evaluate_measurement(CULTURE_CUCUMBER, &m, 0);
    assert(a.level == ALERT_YELLOW && a.kind == ALERT_MOIST_LOW);

    /* Перелив только после 6 часов выше 90. */
    m = ok_cucumber(); m.soil_moist_pct = 95.0f;
    assert(evaluate_measurement(CULTURE_CUCUMBER, &m, 3600).kind != ALERT_OVERWATER);
    a = evaluate_measurement(CULTURE_CUCUMBER, &m, 6 * 3600);
    assert(a.level == ALERT_RED && a.kind == ALERT_OVERWATER);

    /* pH клубники выше нормы, без pH-врача pH не оценивается. */
    m = ok_cucumber(); m.soil_moist_pct = 70.0f; m.soil_temp_c = 21.0f;
    m.ph_valid = true; m.ph = 6.9f;
    a = evaluate_measurement(CULTURE_STRAWBERRY, &m, 0);
    assert(a.level == ALERT_RED && a.kind == ALERT_PH_HIGH);
    m.ph_valid = false;
    assert(evaluate_measurement(CULTURE_STRAWBERRY, &m, 0).level == ALERT_GREEN);

    /* Точка росы при 25 °C и 100% равна температуре воздуха. */
    assert(fabsf(dew_point_c(25.0f, 100.0f) - 25.0f) < 0.1f);
    assert(dew_point_c(25.0f, 50.0f) > 13.0f && dew_point_c(25.0f, 50.0f) < 15.0f);

    /* Антиспам: красный повторно только через 12 часов. */
    alert_state_t st = { {0}, 0, 0 };
    alert_t red = { ALERT_RED, ALERT_FROST, 0, 2, 0 };
    assert(alert_should_send(&st, &red, 100000));
    assert(!alert_should_send(&st, &red, 100000 + 3600));
    assert(alert_should_send(&st, &red, 100000 + 12 * 3600));
    alert_t green = { ALERT_GREEN, ALERT_NONE, 0, 0, 0 };
    assert(!alert_should_send(&st, &green, 200000));

    /* Калибровка pH в две точки и температурная компенсация. */
    ph_cal_t cal = { 1000.0f, 1500.0f, 25.0f, true };
    assert(fabsf(ph_from_raw(&cal, 1500.0f, 25.0f) - 7.0f) < 0.01f);
    assert(fabsf(ph_from_raw(&cal, 1000.0f, 25.0f) - 4.01f) < 0.01f);
    float cold = ph_from_raw(&cal, 1000.0f, 5.0f);
    assert(cold > 3.7f && cold < 4.01f); /* холодный раствор: поправка есть */

    /* Выбросы отбрасываются. */
    m = ok_cucumber(); m.soil_moist_pct = 150.0f;
    assert(!measurement_plausible(&m));

    /* Отсутствующий датчик не роняет пакет и не даёт ложных алертов. */
    m = ok_cucumber();
    m.valid_mask &= ~MEAS_VALID_SOIL_TEMP;
    m.soil_temp_c = -100.0f; /* DS18B20 не ответил */
    assert(measurement_plausible(&m));
    assert(evaluate_measurement(CULTURE_CUCUMBER, &m, 0).level == ALERT_GREEN);
    m = ok_cucumber();
    m.valid_mask &= ~MEAS_VALID_AIR;
    m.air_temp_c = -100.0f; m.air_rh_pct = 0; /* SHT31 не ответил */
    assert(measurement_plausible(&m));
    assert(evaluate_measurement(CULTURE_CUCUMBER, &m, 0).kind != ALERT_FROST);
    /* А влажность при живом датчике по-прежнему ловит сухость. */
    m.soil_moist_pct = 55.0f;
    a = evaluate_measurement(CULTURE_CUCUMBER, &m, 0);
    assert(a.level == ALERT_RED && a.kind == ALERT_DRY);
    m = ok_cucumber();
    m.valid_mask &= ~MEAS_VALID_BATTERY;
    m.battery_v = 0; /* нет делителя батареи */
    assert(measurement_plausible(&m));

    printf("Все хост-тесты логики пройдены\n");
    return 0;
}
