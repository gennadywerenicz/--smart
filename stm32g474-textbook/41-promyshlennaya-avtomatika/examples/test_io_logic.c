/* test_io_logic.c -- хост-тест кирпичей модуля 41. */
#include <assert.h>
#include <stdio.h>
#include "io_logic.h"

int main(void)
{
    /* Дебаунс: дребезг 2 мс не проходит, устойчивые 10 мс -- проходят. */
    debounce_t d;
    debounce_init(&d, 0, 10);
    assert(debounce_update(&d, 1, 0) == 0);
    assert(debounce_update(&d, 0, 2) == 0);
    assert(debounce_update(&d, 1, 4) == 0);
    assert(debounce_update(&d, 1, 13) == 0);
    assert(debounce_update(&d, 1, 14) == 1);

    /* Шкалирование 0..10 бар в milli: 4 мА=0, 12 мА=5000, 20 мА=10000. */
    loop_status_t st;
    assert(scale_4_20ma(400, 0, 10000, &st) == 0 && st == LOOP_OK);
    assert(scale_4_20ma(1200, 0, 10000, &st) == 5000 && st == LOOP_OK);
    assert(scale_4_20ma(2000, 0, 10000, &st) == 10000 && st == LOOP_OK);
    assert(scale_4_20ma(0, 0, 10000, &st) < 0 && st == LOOP_FAIL_LOW);
    assert(scale_4_20ma(2200, 0, 10000, &st) > 10000 && st == LOOP_FAIL_HIGH);

    /* Блокировка: пуск без ограждения запрещён, потеря ограждения
     * в работе -- trip с причиной, сброс только вручную. */
    interlock_t s;
    interlock_init(&s);
    il_inputs_t in = {0, 1, 0, 1, 0, 0}; /* ограждение открыто, пуск */
    assert(interlock_update(&s, &in) == IL_STOPPED);
    in.guard_closed = 1;
    assert(interlock_update(&s, &in) == IL_RUNNING);
    in.start_cmd = 0;
    in.guard_closed = 0;                 /* открыли на ходу */
    assert(interlock_update(&s, &in) == IL_TRIPPED);
    assert(s.trip_reason == TRIP_GUARD);
    in.guard_closed = 1;                 /* закрыли, но сброса нет */
    assert(interlock_update(&s, &in) == IL_TRIPPED);
    in.reset_cmd = 1;
    assert(interlock_update(&s, &in) == IL_STOPPED);

    /* Watchdog канала: 500 мс тишины -- истёк. */
    watchdog_t w;
    watchdog_init(&w, 500, 1000);
    assert(!watchdog_expired(&w, 1500));
    assert(watchdog_expired(&w, 1501));
    watchdog_kick(&w, 2000);
    assert(!watchdog_expired(&w, 2400));

    printf("test_io_logic OK\n");
    return 0;
}
