#include "split_range.h"
#include <assert.h>
#include <stddef.h>
#include <stdio.h>

int main(void)
{
    split_cfg_t cfg = {
        .deadband_enter_permille = 50,
        .deadband_exit_permille = 100,
        .heater_min_permille = 100,
        .heater_max_permille = 1000,
        .fan_min_permille = 200,
        .fan_max_permille = 1000,
        .heater_ramp_up_permille_per_s = 500,
        .heater_ramp_down_permille_per_s = 1000,
        .fan_ramp_up_permille_per_s = 1000,
        .fan_ramp_down_permille_per_s = 250,
        .interlock_dwell_ms = 500,
        .valve_enabled = true,
        .valve_on_fan_permille = 600,
        .valve_off_fan_permille = 400,
        .valve_fault_open = true,
        .fault_fan_permille = 1000,
        .fault_fan_ramp_permille_per_s = 0};
    split_t s; split_out_t o;
    split_init(&s);

    /* Deadband с гистерезисом: из idle старт только от |u|>=100,
       активная сторона держится до |u|<=50. */
    assert(split_step(&s, &cfg, 80, false, 100, &o));
    assert(o.state == SPLIT_IDLE && o.fan_permille == 0 && o.heater_permille == 0);
    assert(split_step(&s, &cfg, 100, false, 100, &o));
    assert(o.state == SPLIT_COOLING && o.fan_permille == 100); /* цель 200, рампа */
    assert(split_step(&s, &cfg, 100, false, 100, &o));
    assert(o.fan_permille == 200); /* минимум карты достигнут */
    assert(split_step(&s, &cfg, 80, false, 100, &o));
    assert(o.state == SPLIT_COOLING); /* гистерезис: ещё не idle */
    assert(split_step(&s, &cfg, 50, false, 100, &o));
    assert(o.state == SPLIT_IDLE && o.heater_permille == 0);

    /* Полный нагрев: рампа 500/с, вентилятор при этом 0. */
    split_init(&s);
    assert(split_step(&s, &cfg, -1000, false, 100, &o));
    assert(o.state == SPLIT_HEATING && o.heater_permille == 50 && o.fan_permille == 0);
    assert(split_step(&s, &cfg, -1000, false, 900, &o));
    assert(o.heater_permille == 500);
    assert(split_step(&s, &cfg, -1000, false, 1000, &o));
    assert(o.heater_permille == 1000 && o.fan_permille == 0);

    /* Смена стороны: выдержка 500 мс с обоими выходами 0. */
    assert(split_step(&s, &cfg, 1000, false, 100, &o));
    assert(o.state == SPLIT_SWITCHING && o.interlocked);
    assert(o.heater_permille == 0 && o.fan_permille == 0);
    assert(split_step(&s, &cfg, 1000, false, 400, &o));
    assert(o.state == SPLIT_SWITCHING && o.fan_permille == 0);
    assert(split_step(&s, &cfg, 1000, false, 100, &o));
    assert(o.state == SPLIT_COOLING && o.fan_permille == 100);
    assert(o.heater_permille == 0 && o.valve_open); /* цель вентилятора 1000 */

    /* Клапан закрывается по нижнему порогу цели, не щёлкает на одном. */
    assert(split_step(&s, &cfg, 300, false, 100, &o));
    assert(!o.valve_open); /* цель около 378, ниже off=400 */

    /* FAULT: нагреватель сразу 0, вентилятор сразу 1000, клапан аварийно открыт. */
    split_init(&s);
    assert(split_step(&s, &cfg, -1000, false, 2000, &o));
    assert(o.heater_permille == 1000);
    assert(split_step(&s, &cfg, -1000, true, 100, &o));
    assert(o.state == SPLIT_FAULT && o.fault);
    assert(o.heater_permille == 0 && o.fan_permille == 1000 && o.valve_open);
    /* После FAULT возврат через idle/deadband, не прямо в нагрев по старому u. */
    assert(split_step(&s, &cfg, 0, false, 100, &o));
    assert(o.state == SPLIT_IDLE && o.heater_permille == 0);

    /* Без клапана выход клапана всегда закрыт, включая FAULT. */
    split_cfg_t cfg_no_valve = cfg;
    cfg_no_valve.valve_enabled = false;
    split_init(&s);
    assert(split_step(&s, &cfg_no_valve, 0, true, 100, &o));
    assert(!o.valve_open && o.fan_permille == 1000 && o.heater_permille == 0);

    /* Указатели и массив DMA: адрес один, типы и шаг арифметики разные. */
    uint16_t adc_buf[2] = {815, 613};
    uint16_t *p = adc_buf;              /* decay: указатель на первый элемент */
    uint16_t (*whole)[2] = &adc_buf;    /* указатель на весь массив */
    assert(p == &adc_buf[0]);
    assert((void *)p == (void *)whole); /* численный адрес совпадает */
    assert((char *)(p + 1) - (char *)p == 2);         /* шаг uint16_t */
    assert((char *)(whole + 1) - (char *)whole == 4); /* шаг массива из двух */
    assert(sizeof(adc_buf) == 4 && sizeof(p) == sizeof(void *));
    /* Каст для HAL не копирует данные и не создаёт объект uint32_t:
       адрес тот же, меняется только тип выражения. */
    uint32_t *hal_buf = (uint32_t *)adc_buf;
    assert((void *)hal_buf == (void *)adc_buf);
    /* Указатель на указатель: *pp — сам p, **pp — значение. */
    uint16_t other = 1081;
    uint16_t **pp = &p;
    assert(**pp == 815);
    *pp = &other; /* переставили p через pp */
    assert(p == &other && *p == 1081 && adc_buf[0] == 815);

    puts("tz5 split-range/pointer tests: OK");
    return 0;
}
