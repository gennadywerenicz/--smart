#include "iso_eval.h"
#include "config.h"

/* Механизм, как контроль изоляции в ШУ в ОПУ:
 * два высокоомных делителя тянут кузов к середине между шинами.
 * Изоляция цела — кузов посередине, U+ = -U-, сдвиг D = 0.
 * Утечка с одной стороны притягивает кузов к этой шине, |D| растёт.
 * Ничего не подаём: напряжение даёт сама машина, ток делителей — микроамперы.
 *
 * Слепое место метода: симметричная утечка с обеих сторон сдвига не даёт.
 * Это честно указано в документации, кодом не лечится. */

static int32_t abs32(int32_t x) { return x < 0 ? -x : x; }

iso_result_t iso_evaluate(int32_t u_plus_mv, int32_t u_minus_mv,
                          bool adc_ok, iso_state_t prev_state)
{
    iso_result_t r = {0};
    r.u_plus_mv = u_plus_mv;
    r.u_minus_mv = u_minus_mv;
    r.bus_mv = u_plus_mv - u_minus_mv;

    /* Fail-safe прежде всего: нет достоверного измерения — честное
     * «не меряется», а не ложное «отлично». */
    if (!adc_ok || r.bus_mv < CFG_MIN_BUS_VOLTAGE_V * 1000) {
        r.state = ISO_NO_MEASURE;
        return r;
    }
    if (r.bus_mv > CFG_MAX_BUS_VOLTAGE_V * 1000 ||
        u_plus_mv < 0 || u_minus_mv > 0) {
        /* Знаки перепутаны или вход в насыщении: обрыв нижнего плеча,
         * пробой делителя, переполюсовка при монтаже. */
        r.state = ISO_NO_MEASURE;
        r.channel_fault = true;
        return r;
    }

    r.shift_permille = (int32_t)(((int64_t)(u_plus_mv + u_minus_mv) * 1000) / r.bus_mv);
    int32_t d = abs32(r.shift_permille);

    /* Оценка R изоляции для односторонней утечки:
     * |D| = Rd / (Rd + 2R)  =>  R = Rd * (1-|D|) / (2|D|), Rd — делитель к кузову.
     * Это оценка порядка величины, а не лабораторный замер. */
    if (d > 0 && d < 1000) {
        r.r_iso_kohm = (uint32_t)(((uint64_t)CFG_DIVIDER_TO_CHASSIS_KOHM *
                                   (uint32_t)(1000 - d)) / (uint32_t)(2 * d));
    }

    /* Пороги с гистерезисом: ухудшение — сразу по порогу,
     * улучшение — только когда сдвиг ушёл ниже порога минус гистерезис.
     * Так шкала не мигает на границе, а авария не маскируется. */
    int32_t t_exc = CFG_D_EXCELLENT_PERMILLE;
    int32_t t_good = CFG_D_GOOD_PERMILLE;
    int32_t t_marg = CFG_D_MARGINAL_PERMILLE;
    if (prev_state == ISO_GOOD || prev_state == ISO_MARGINAL || prev_state == ISO_BREAKDOWN)
        t_exc -= CFG_D_HYSTERESIS_PERMILLE;
    if (prev_state == ISO_MARGINAL || prev_state == ISO_BREAKDOWN)
        t_good -= CFG_D_HYSTERESIS_PERMILLE;
    if (prev_state == ISO_BREAKDOWN)
        t_marg -= CFG_D_HYSTERESIS_PERMILLE;

    if (d < t_exc)       r.state = ISO_EXCELLENT;
    else if (d < t_good) r.state = ISO_GOOD;
    else if (d < t_marg) r.state = ISO_MARGINAL;
    else                 r.state = ISO_BREAKDOWN;
    return r;
}

const char *iso_state_name(iso_state_t s)
{
    switch (s) {
    case ISO_EXCELLENT:  return "EXCELLENT";
    case ISO_GOOD:       return "GOOD";
    case ISO_MARGINAL:   return "MARGINAL";
    case ISO_NO_MEASURE: return "NO_MEASURE";
    case ISO_BREAKDOWN:  return "BREAKDOWN";
    }
    return "NO_MEASURE";
}
