/* Хост-тест логики прошивки: тот же C-код, что на МК, собран gcc на ПК.
 * Правило: логика (расчёт, состояния, фильтры) не трогает регистры —
 * тогда её можно гонять без платы. Регистры/HAL — тонкий слой отдельно.
 * Сборка и запуск: gcc -std=c11 -Wall -Wextra -o host_test host_test.c
 *                  ./host_test
 * В реальном проекте функции ниже лежат в logic.c/logic.h и линкуются
 * и в прошивку, и в этот тест; здесь всё в одном файле для наглядности.
 */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>

/* --- логика как в прошивке (без HAL и регистров) --- */

/* Ограничение уставки тока, мА. */
static int32_t clamp_current_ma(int32_t req_ma, int32_t limit_ma)
{
    if (req_ma < 0) return 0;
    if (req_ma > limit_ma) return limit_ma;
    return req_ma;
}

/* EMA-фильтр тока: y += (x - y) / 4. См. модуль 15, приём EMA. */
static int32_t ema_step(int32_t y, int32_t x)
{
    return y + (x - y) / 4;
}

typedef enum { ST_STOP, ST_RUN, ST_FAULT } state_t;

/* Переход состояния: FAULT липкий, выход только явным сбросом. */
static state_t state_next(state_t s, int start_req, int fault, int reset)
{
    if (fault) return ST_FAULT;
    if (s == ST_FAULT) return reset ? ST_STOP : ST_FAULT;
    if (s == ST_STOP && start_req) return ST_RUN;
    if (s == ST_RUN && !start_req) return ST_STOP;
    return s;
}

/* --- тесты: каждый assert — проверяемый факт, не «вроде работает» --- */
int main(void)
{
    assert(clamp_current_ma(5000, 10000) == 5000);
    assert(clamp_current_ma(15000, 10000) == 10000);
    assert(clamp_current_ma(-100, 10000) == 0);

    int32_t y = 0;
    for (int i = 0; i < 40; i++) y = ema_step(y, 10000);
    assert(y > 9900 && y <= 10000); /* сошёлся к входу, не перелетел */

    assert(state_next(ST_STOP, 1, 0, 0) == ST_RUN);
    assert(state_next(ST_RUN, 1, 1, 0) == ST_FAULT);
    assert(state_next(ST_FAULT, 1, 0, 0) == ST_FAULT); /* сам не оживает */
    assert(state_next(ST_FAULT, 0, 0, 1) == ST_STOP);

    printf("host_test OK: clamp, EMA, state machine\n");
    return 0;
}
