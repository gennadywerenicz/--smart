/* Фрагмент LVGL: экран меню, список, фокус под энкодер.
 * ОБРАЗЕЦ для переноса в свой проект, НЕ готовая прошивка:
 * в рамках модуля 36 на железе не собирался и не проверялся.
 * Версию LVGL в проекте фиксируй (проверено по API LVGL 8/9 в общих чертах,
 * имена функций сверяй с документацией своей версии).
 * Логика переходов - конечный автомат из menu_logic.py, LVGL только рисует.
 * Идея: Геннадий Веренич · Реализация: Muse */
#include "lvgl.h"

static lv_obj_t *lbl_value;   /* значение на главном экране */
static lv_group_t *grp;       /* группа фокуса для энкодера/кнопок */

static void menu_item_cb(lv_event_t *e)
{
    /* Событие нажатия пункта: здесь вызывай переход автомата меню,
       а не рисуй экраны прямо в обработчике. */
    const char *txt = lv_list_get_btn_text(
        lv_event_get_target(e), lv_event_get_target(e));
    (void)txt; /* TODO: menu_event(EV_OK) с индексом пункта */
}

void ui_menu_create(void)
{
    lv_obj_t *scr = lv_scr_act();
    lv_obj_t *list = lv_list_create(scr);
    lv_obj_set_size(list, lv_pct(100), lv_pct(100));

    /* Крупные пункты: высота строки под палец/перчатку и читаемость
       с метра важнее плотности списка. */
    lv_obj_t *btn;
    btn = lv_list_add_btn(list, LV_SYMBOL_SETTINGS, "Порог влажности");
    lv_obj_set_height(btn, 56);
    lv_obj_add_event_cb(btn, menu_item_cb, LV_EVENT_CLICKED, NULL);

    btn = lv_list_add_btn(list, LV_SYMBOL_REFRESH, "Период опроса");
    lv_obj_set_height(btn, 56);
    lv_obj_add_event_cb(btn, menu_item_cb, LV_EVENT_CLICKED, NULL);

    btn = lv_list_add_btn(list, LV_SYMBOL_EYE_OPEN, "Яркость");
    lv_obj_set_height(btn, 56);
    lv_obj_add_event_cb(btn, menu_item_cb, LV_EVENT_CLICKED, NULL);

    /* Энкодер/кнопки: ввод - устройством LVGL, фокус - группой.
       Фокус обязан быть видимым: стиль фокуса не убирай ради красоты. */
    grp = lv_group_create();
    lv_group_add_obj(grp, list);
    /* lv_indev_set_group(encoder_indev, grp);  // свой indev из BSP */
}

void ui_show_value(const char *text)
{
    if (lbl_value) lv_label_set_text(lbl_value, text);
}
