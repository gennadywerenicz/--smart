#include "priemy_logic.h"
#include <assert.h>
#include <stdio.h>
int main(void) {
    int32_t out;
    /* Интерполяция: NTC отрезок и ШИМ отрезок, вне таблицы отказ. */
    const priemy_point_t ntc[] = {{1650,500},{2050,400}};
    assert(interp_i32(1850, ntc, 2, &out) && out == 450);
    const priemy_point_t pwm[] = {{500,0},{700,1000}};
    assert(interp_i32(550, pwm, 2, &out) && out == 250);
    assert(interp_i32(650, pwm, 2, &out) && out == 750);
    assert(!interp_i32(499, pwm, 2, &out));
    /* EMA не застревает: 45 -> 49 при K=4 в десятых градуса. */
    ema_q4_t ema = {0};
    assert(ema_q4_step(&ema, 450, 4, &out) && out == 450);
    assert(ema_q4_step(&ema, 490, 4, &out) && out == 460);
    assert(ema_q4_step(&ema, 490, 4, &out) && out == 468);
    /* Oversampling среднее. */
    const uint16_t v[] = {100,102,98,100};
    uint32_t mean; assert(oversample_mean_u16(v,4,&mean) && mean == 100);
    /* Гистерезис держит состояние между порогами. */
    bool fan = false;
    fan = hyst_step(fan, 599, 600, 550); assert(!fan);
    fan = hyst_step(fan, 600, 600, 550); assert(fan);
    fan = hyst_step(fan, 560, 600, 550); assert(fan);
    fan = hyst_step(fan, 550, 600, 550); assert(!fan);
    /* FAULT по счётчикам. */
    fault_counter_t f = {0};
    assert(!fault_counter_step(&f,false,3,2));
    assert(!fault_counter_step(&f,false,3,2));
    assert(fault_counter_step(&f,false,3,2));
    assert(fault_counter_step(&f,true,3,2));
    assert(!fault_counter_step(&f,true,3,2));
    /* Рампа линейная: 1000/с, шаг 100 мс = 100. */
    assert(slew_step(0,1000,1000,100) == 100);
    assert(slew_step(950,1000,1000,100) == 1000);
    assert(slew_step(1000,0,500,100) == 950);
    /* PID: знак, насыщение, интеграл не накручивается в насыщении. */
    pid_cfg_t cfg = {20000,500,0,0,1000};
    pid_t pid = {0};
    assert(pid_step(&pid,&cfg,550,500,100) > 0);
    pid_t pid2 = {0};
    for (int i=0;i<100;i++) assert(pid_step(&pid2,&cfg,550,0,100)==1000);
    int64_t frozen = pid2.integral;
    pid_step(&pid2,&cfg,550,0,100);
    assert(pid2.integral == frozen);
    /* Debounce: дребезг не даёт события, устойчивое нажатие даёт одно. */
    debounce_t db = {0}; bool edge;
    debounce_step(&db,true,3,&edge); assert(!edge);
    debounce_step(&db,false,3,&edge); assert(!edge);
    debounce_step(&db,true,3,&edge); assert(!edge);
    debounce_step(&db,true,3,&edge); assert(!edge);
    debounce_step(&db,true,3,&edge); assert(edge);
    debounce_step(&db,true,3,&edge); assert(!edge);
    puts("priemy tests OK");
    return 0;
}
