/* test_dozimetr.c - хост-тесты ядра дозиметра.
 * Сборка и запуск: sh tests/run.sh
 * Идея: Геннадий Веренич · Реализация: Muse
 */
#include <stdio.h>
#include <math.h>
#include "dozimetr.h"

static int passed = 0, failed = 0;
#define CHECK(name, cond) do { \
    if (cond) { passed++; } \
    else { failed++; printf("FAIL: %s (line %d)\n", name, __LINE__); } \
} while (0)
#define NEAR(a, b, tol) (fabsf((a) - (b)) <= (tol))

/* Прогон N секунд с постоянной скоростью имп/с (дробную часть
 * размазываем по секундам, как в жизни). */
static void feed(doz_t *d, float cps, int seconds)
{
    float acc = 0.0f;
    for (int i = 0; i < seconds; i++) {
        acc += cps;
        uint32_t n = (uint32_t)acc;
        acc -= (float)n;
        doz_tick_1s(d, n);
    }
}

int main(void)
{
    doz_t d;

    /* 1. Обычный фон: 20 CPM = 0,333 имп/с.
     * Ожидаем ~0,15 мкЗв/ч и уровень OK. */
    doz_init(&d, 0);
    feed(&d, 20.0f / 60.0f, 120);
    CHECK("background CPM ~20", NEAR(doz_cpm(&d), 20.0f, 4.0f));
    CHECK("background uSv/h ~0.15", NEAR(doz_usv_h(&d), 0.152f, 0.04f));
    CHECK("background level OK", doz_level(&d) == DOZ_OK);
    /* Ошибка на фоне: в окне 60 с набрано ~20 импульсов -> 22%. */
    CHECK("background rel error ~22%",
          NEAR(doz_rel_error(&d), 0.22f, 0.08f));

    /* 2. Повышенный фон 0,5 мкЗв/ч: CPM = 0,5/0,0076 = 66. */
    doz_init(&d, 0);
    feed(&d, 66.0f / 60.0f, 120);
    CHECK("elevated level", doz_level(&d) == DOZ_ELEVATED);

    /* 3. Предупреждение 2 мкЗв/ч: CPM = 263, окно укорачивается,
     * ошибка падает примерно до 10%. */
    doz_init(&d, 0);
    feed(&d, 263.0f / 60.0f, 60);
    CHECK("warning level", doz_level(&d) == DOZ_WARNING);
    CHECK("warning rel error ~10%", doz_rel_error(&d) <= 0.11f);

    /* 4. Опасно 20 мкЗв/ч и очень опасно 200 мкЗв/ч. */
    doz_init(&d, 0);
    feed(&d, 20.0f / 0.0076f / 60.0f, 30);
    CHECK("danger level", doz_level(&d) == DOZ_DANGER);
    doz_init(&d, 0);
    feed(&d, 200.0f / 0.0076f / 60.0f, 30);
    CHECK("severe level", doz_level(&d) == DOZ_SEVERE);

    /* 5. Мёртвое время: наблюдаемые 1000 имп/с при tau=190 мкс
     * теряют 19%, истинная скорость 1235 имп/с. */
    CHECK("deadtime 1000cps -> 1235",
          NEAR(doz_deadtime_correct_cps(1000.0f), 1234.6f, 2.0f));
    CHECK("deadtime low rate untouched",
          NEAR(doz_deadtime_correct_cps(1.0f), 1.0f, 0.001f));

    /* 6. Насыщение: 2500 имп/с - цифра недостоверна, уровень
     * обязан быть SATURATED, а не спокойный. */
    doz_init(&d, 0);
    feed(&d, 2500.0f, 10);
    CHECK("saturation level", doz_level(&d) == DOZ_SATURATED);

    /* 7. Накопленная доза: 1 час при 1 мкЗв/ч = 1 мкЗв.
     * CPM для 1 мкЗв/ч = 131,6, имп/с = 2,19. */
    doz_init(&d, 0);
    feed(&d, 1.0f / 0.0076f / 60.0f, 3600);
    CHECK("dose 1h at 1uSv/h = 1uSv",
          fabs(doz_dose_usv(&d) - 1.0) < 0.05);

    /* 8. Гистерезис: поднялись в WARNING, фон упал до 0,9
     * (ниже порога 1,0, но выше 0,8) - уровень держится.
     * Упал до 0,5 - отпускает в ELEVATED. */
    doz_init(&d, 0);
    feed(&d, 2.0f / 0.0076f / 60.0f, 60);
    CHECK("hyst: warning set", doz_level(&d) == DOZ_WARNING);
    feed(&d, 0.9f / 0.0076f / 60.0f, 120);
    CHECK("hyst: warning holds at 0.9", doz_level(&d) == DOZ_WARNING);
    feed(&d, 0.5f / 0.0076f / 60.0f, 120);
    CHECK("hyst: drops to elevated at 0.5",
          doz_level(&d) == DOZ_ELEVATED);

    /* 9. Калибровочный коэффициент: с 0,0057 тот же CPM даёт
     * дозу в 0,0076/0,0057 = 1,33 раза меньше. */
    doz_t d2;
    doz_init(&d, 0);
    doz_init(&d2, 0.0057f);
    feed(&d, 1.0f, 120);
    feed(&d2, 1.0f, 120);
    CHECK("calibration factor scales dose",
          NEAR(doz_usv_h(&d) / doz_usv_h(&d2), 1.333f, 0.01f));

    /* 10. Тишина: ни одного импульса - CPM 0, ошибка 100%,
     * уровень OK, но прошивка по hv_ok решает, верить ли. */
    doz_init(&d, 0);
    feed(&d, 0.0f, 60);
    CHECK("silence CPM 0", doz_cpm(&d) == 0.0f);
    CHECK("silence rel error 100%", doz_rel_error(&d) == 1.0f);

    printf("dozimetr tests: %d passed, %d failed\n", passed, failed);
    return failed ? 1 : 0;
}
