/* Поправка измерения в прошивке: прямая и кусочно-линейная таблица.
 *
 * Компиляция и проверка на ПК:
 *   gcc -std=c11 -Wall -Wextra -DCALIB_TEST_MAIN calibration_correction.c -o /tmp/calib_test && /tmp/calib_test
 * В прошивке убери CALIB_TEST_MAIN и подставь коэффициенты из протокола
 * калибровки (см. ../05-protokol-i-podpis-rezultata.md).
 *
 * Главное правило: вне диапазона точек поправка НЕ проверена. Функции
 * возвращают флаг extrapolated, чтобы вызывающий код мог пометить
 * результат как недостоверный, а не молча выдать красивую цифру.
 */
#include <stdbool.h>
#include <stddef.h>

typedef struct {
    float raw; /* что показал прибор/АЦП до поправки */
    float ref; /* что было на самом деле по эталону */
} calib_point_t;

/* Прямая поправка: corrected = a * raw + b. */
float calib_apply_linear(float raw, float a, float b)
{
    return a * raw + b;
}

/* Кусочно-линейная поправка по таблице точек, отсортированных по raw.
 * Возвращает исправленное значение; *extrapolated = true, если raw вне
 * таблицы (значение тогда — продолжение крайнего отрезка, верить нельзя).
 */
float calib_apply_piecewise(float raw, const calib_point_t *pts, size_t n,
                            bool *extrapolated)
{
    if (extrapolated != NULL) {
        *extrapolated = false;
    }
    if (pts == NULL || n == 0) {
        if (extrapolated != NULL) {
            *extrapolated = true;
        }
        return raw; /* нет калибровки — честно отдаём сырое */
    }
    if (n == 1) {
        if (extrapolated != NULL) {
            *extrapolated = (raw != pts[0].raw);
        }
        return raw + (pts[0].ref - pts[0].raw); /* только сдвиг нуля */
    }
    size_t i = 0;
    if (raw <= pts[0].raw) {
        i = 0;
        if (extrapolated != NULL) {
            *extrapolated = (raw < pts[0].raw);
        }
    } else if (raw >= pts[n - 1].raw) {
        i = n - 2;
        if (extrapolated != NULL) {
            *extrapolated = (raw > pts[n - 1].raw);
        }
    } else {
        while (i + 1 < n - 1 && raw > pts[i + 1].raw) {
            i++;
        }
    }
    float x1 = pts[i].raw, y1 = pts[i].ref;
    float x2 = pts[i + 1].raw, y2 = pts[i + 1].ref;
    if (x2 == x1) {
        return y1;
    }
    return y1 + (raw - x1) * (y2 - y1) / (x2 - x1);
}

#ifdef CALIB_TEST_MAIN
#include <assert.h>
#include <math.h>
#include <stdio.h>

int main(void)
{
    /* Точки из примера модуля: сырое:эталон. */
    const calib_point_t pts[] = {
        {0.2f, 0.0f}, {10.3f, 10.0f}, {20.5f, 20.0f},
        {30.4f, 30.0f}, {40.6f, 40.0f},
    };
    bool ex = true;
    float v = calib_apply_piecewise(15.4f, pts, 5, &ex);
    assert(!ex && fabsf(v - 15.0f) < 1e-4f);
    v = calib_apply_piecewise(50.0f, pts, 5, &ex);
    assert(ex); /* вне диапазона — флаг обязан подняться */
    v = calib_apply_linear(20.5f, 0.9910618f, -0.2176603f);
    assert(fabsf(v - 20.099f) < 1e-3f);
    printf("calibration_correction test: OK\n");
    return 0;
}
#endif
