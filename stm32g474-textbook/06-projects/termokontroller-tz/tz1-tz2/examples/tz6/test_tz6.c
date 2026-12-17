#include "menu.h"
#include <assert.h>
#include <stdio.h>

static menu_cfg_t cfg = {
    .debounce_ms = 30, .long_press_ms = 800, .repeat_ms = 200,
    .edit_timeout_ms = 15000, .manual_duration_ms = 3000,
    .setpoint_min_x10 = 200, .setpoint_max_x10 = 800,
    .setpoint_step_x10 = 5, .setpoint_long_step_x10 = 20};
static menu_t menu;
static menu_out_t out;

static void poll(uint32_t mask, bool fault, uint32_t now)
{
    assert(menu_poll(&menu, &cfg, mask, fault, now, &out));
}
/* Короткое нажатие с опросом 10 мс по краям: debounce 30 мс. */
static void tap(menu_button_t btn, uint32_t t0)
{
    poll(MENU_MASK(btn), false, t0);
    poll(MENU_MASK(btn), false, t0 + 30);
    poll(0, false, t0 + 60);
    poll(0, false, t0 + 90);
}

int main(void)
{
    menu_init(&menu, 550);
    poll(0, false, 0);
    /* Дребезг OK короче debounce в edit не входит. */
    poll(MENU_MASK(MENU_BTN_OK), false, 10);
    poll(0, false, 20);
    poll(MENU_MASK(MENU_BTN_OK), false, 30);
    poll(0, false, 40);
    assert(out.state == MENU_VIEW);
    /* Устойчивый OK входит в edit, отпускание того же нажатия не save. */
    poll(MENU_MASK(MENU_BTN_OK), false, 100);
    poll(MENU_MASK(MENU_BTN_OK), false, 130);
    assert(out.state == MENU_EDIT_SETPOINT && out.draft_x10 == 550);
    poll(0, false, 200);
    poll(0, false, 230);
    assert(out.state == MENU_EDIT_SETPOINT && !out.save_event);
    /* UP коротко: +0,5 C. Удержание UP: повтор крупным шагом. */
    tap(MENU_BTN_UP, 300);
    assert(out.draft_x10 == 555 && out.setpoint_x10 == 550);
    poll(MENU_MASK(MENU_BTN_UP), false, 500);
    poll(MENU_MASK(MENU_BTN_UP), false, 530);
    assert(out.draft_x10 == 560);
    poll(MENU_MASK(MENU_BTN_UP), false, 1330); /* long */
    poll(MENU_MASK(MENU_BTN_UP), false, 1530); /* repeat +2,0 C */
    assert(out.draft_x10 == 580);
    poll(0, false, 1600);
    poll(0, false, 1630);
    /* Короткий OK: save событие, значение применено. */
    poll(MENU_MASK(MENU_BTN_OK), false, 1700);
    poll(MENU_MASK(MENU_BTN_OK), false, 1730);
    poll(0, false, 1800);
    poll(0, false, 1830);
    assert(out.state == MENU_VIEW && out.save_event && out.setpoint_x10 == 580);

    /* Комбинация UP+DOWN в edit: cancel, сохранённое значение не меняется. */
    tap(MENU_BTN_OK, 2000);
    assert(out.state == MENU_EDIT_SETPOINT);
    tap(MENU_BTN_UP, 2200);
    assert(out.draft_x10 == 585);
    uint32_t combo = MENU_MASK(MENU_BTN_UP) | MENU_MASK(MENU_BTN_DOWN);
    poll(combo, false, 2400);
    poll(combo, false, 2430);
    assert(out.state == MENU_VIEW && out.setpoint_x10 == 580 && !out.save_event);
    poll(0, false, 2500);
    poll(0, false, 2530);

    /* Длинный OK в edit: cancel. */
    tap(MENU_BTN_OK, 2700);
    tap(MENU_BTN_DOWN, 2900);
    assert(out.draft_x10 == 575);
    poll(MENU_MASK(MENU_BTN_OK), false, 3100);
    poll(MENU_MASK(MENU_BTN_OK), false, 3130);
    poll(MENU_MASK(MENU_BTN_OK), false, 3930);
    assert(out.state == MENU_VIEW && out.setpoint_x10 == 580);
    poll(0, false, 4000);
    poll(0, false, 4030);

    /* Таймаут edit: cancel без save. */
    tap(MENU_BTN_OK, 4200);
    tap(MENU_BTN_UP, 4400);
    assert(out.draft_x10 == 585);
    poll(0, true, 4490 + 15000);
    assert(out.state == MENU_VIEW && out.setpoint_x10 == 580);
    assert(out.fault_visible); /* FAULT виден и после cancel */

    /* Manual: выбор DOWN, OK включает на время, FAULT при этом виден,
       по таймауту manual сам выключается. */
    tap(MENU_BTN_DOWN, 20000);
    assert(out.selected == MENU_ITEM_MANUAL);
    poll(MENU_MASK(MENU_BTN_OK), true, 20200);
    poll(MENU_MASK(MENU_BTN_OK), true, 20230);
    assert(out.state == MENU_MANUAL && out.manual_active && out.manual_event);
    assert(out.fault_visible);
    poll(0, true, 20300);
    poll(0, true, 20330);
    poll(0, true, 23230);
    assert(out.state == MENU_VIEW && !out.manual_active && out.manual_event);
    assert(out.fault_visible);

    puts("tz6 menu tests: OK");
    return 0;
}
