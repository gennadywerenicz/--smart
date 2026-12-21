/* io_logic.c -- кирпичи уровня 1 (модуль 41, файлы 01/03):
 * дебаунс дискретного входа, шкалирование 4-20 мА в целых,
 * блокировка состоянием, failsafe по сторожевому таймеру канала.
 * Чистый C11 без железа: та же логика ляжет в ПЛК-стиль скан на МК.
 * Проверка: gcc -std=c11 -Wall -Wextra -o /tmp/t41 io_logic.c test_io_logic.c && /tmp/t41
 */
#include "io_logic.h"

/* Дебаунс: выход меняется, только если вход держался stable_ms.
 * now_ms -- монотонное время; переполнение uint32 обрабатывается
 * вычитанием без знака. */
void debounce_init(debounce_t *d, int initial, uint32_t stable_ms)
{
    d->out = initial ? 1 : 0;
    d->candidate = d->out;
    d->since_ms = 0;
    d->stable_ms = stable_ms;
}

int debounce_update(debounce_t *d, int raw, uint32_t now_ms)
{
    raw = raw ? 1 : 0;
    if (raw != d->candidate) {
        d->candidate = raw;
        d->since_ms = now_ms;
    }
    if (d->candidate != d->out &&
        (uint32_t)(now_ms - d->since_ms) >= d->stable_ms) {
        d->out = d->candidate;
    }
    return d->out;
}

/* Шкалирование тока петли в целых: ma_x100 (1200 = 12.00 мА),
 * результат в тысячных долях шкалы lo..hi (milli-units),
 * статус по NAMUR NE43. Целая арифметика -- как в контроллере
 * без FPU-нагрузки в быстром скане. */
int32_t scale_4_20ma(int32_t ma_x100, int32_t lo_milli, int32_t hi_milli,
                     loop_status_t *status)
{
    if (ma_x100 < 360)
        *status = LOOP_FAIL_LOW;       /* обрыв/отказ, не ноль величины */
    else if (ma_x100 > 2100)
        *status = LOOP_FAIL_HIGH;
    else if (ma_x100 < 380)
        *status = LOOP_UNDERRANGE;
    else if (ma_x100 > 2050)
        *status = LOOP_OVERRANGE;
    else
        *status = LOOP_OK;
    /* (ma-4)/16 шкалы; int64 внутри, чтобы не переполниться на hi-lo. */
    int64_t num = (int64_t)(ma_x100 - 400) * (hi_milli - lo_milli);
    return lo_milli + (int32_t)(num / 1600);
}

/* Блокировка насоса состоянием, а не вложенными условиями:
 * пуск разрешён только при закрытом ограждении, уровне в норме и
 * отсутствии аварии; потеря любого условия в работе -- останов
 * с зафиксированной причиной до ручного сброса. */
void interlock_init(interlock_t *s)
{
    s->state = IL_STOPPED;
    s->trip_reason = TRIP_NONE;
}

il_state_t interlock_update(interlock_t *s, const il_inputs_t *in)
{
    int permissive = in->guard_closed && in->level_ok && !in->fault;
    switch (s->state) {
    case IL_STOPPED:
        if (in->start_cmd && permissive) {
            s->state = IL_RUNNING;
            s->trip_reason = TRIP_NONE;
        }
        break;
    case IL_RUNNING:
        if (!permissive) {
            s->state = IL_TRIPPED;
            s->trip_reason = !in->guard_closed ? TRIP_GUARD
                             : !in->level_ok  ? TRIP_LEVEL
                                              : TRIP_FAULT;
        } else if (in->stop_cmd) {
            s->state = IL_STOPPED;
        }
        break;
    case IL_TRIPPED:
        /* Сброс только вручную и только когда причина ушла:
         * закрытие ограждения само по себе не пуск. */
        if (in->reset_cmd && permissive) {
            s->state = IL_STOPPED;
            s->trip_reason = TRIP_NONE;
        }
        break;
    }
    return s->state;
}

/* Сторожевой таймер канала команд (сеть/heartbeat): приёмник
 * обязан сам уйти в безопасное состояние по таймауту, а не
 * держать последнюю команду вечно (модуль 41, файл 02). */
void watchdog_init(watchdog_t *w, uint32_t timeout_ms, uint32_t now_ms)
{
    w->timeout_ms = timeout_ms;
    w->last_kick_ms = now_ms;
}

void watchdog_kick(watchdog_t *w, uint32_t now_ms)
{
    w->last_kick_ms = now_ms;
}

int watchdog_expired(const watchdog_t *w, uint32_t now_ms)
{
    return (uint32_t)(now_ms - w->last_kick_ms) > w->timeout_ms;
}
