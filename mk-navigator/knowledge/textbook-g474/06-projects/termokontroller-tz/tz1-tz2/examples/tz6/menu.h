#ifndef TZ6_MENU_H
#define TZ6_MENU_H
#include <stdbool.h>
#include <stdint.h>

/* ТЗ-6: чистое меню OLED + 3 кнопки. Опрос raw-уровней каждые 5..10 мс из
   главного цикла; debounce, длинные нажатия и комбинации здесь, не в ISR.
   Дисплей и NVS сюда не входят: меню отдаёт события save/manual и модель
   экрана, драйвер SSD1306 и хранение — отдельные слои приложения. */

typedef enum {
    MENU_BTN_UP = 0,
    MENU_BTN_DOWN,
    MENU_BTN_OK,
    MENU_BTN_COUNT
} menu_button_t;
#define MENU_MASK(btn) (1U << (btn))

typedef enum {
    MENU_VIEW = 0,
    MENU_EDIT_SETPOINT,
    MENU_MANUAL
} menu_state_t;

typedef enum {
    MENU_ITEM_SETPOINT = 0,
    MENU_ITEM_MANUAL,
    MENU_ITEM_COUNT
} menu_item_t;

typedef struct {
    uint32_t debounce_ms;       /* устойчивый уровень перед событием */
    uint32_t long_press_ms;
    uint32_t repeat_ms;         /* повтор UP/DOWN при удержании в edit */
    uint32_t edit_timeout_ms;   /* бездействие в edit = cancel */
    uint32_t manual_duration_ms;
    int16_t setpoint_min_x10;
    int16_t setpoint_max_x10;
    int16_t setpoint_step_x10;       /* короткое нажатие */
    int16_t setpoint_long_step_x10;  /* повтор при удержании */
} menu_cfg_t;

typedef struct {
    bool candidate_pressed;
    bool stable_pressed;
    bool long_fired;
    uint32_t candidate_since_ms;
    uint32_t pressed_since_ms;
    uint32_t last_repeat_ms;
} menu_button_state_t;

typedef struct {
    menu_state_t state;
    menu_item_t selected;
    int16_t setpoint_x10; /* сохранённое значение */
    int16_t draft_x10;    /* редактируемое, до save не применяется */
    bool manual_active;
    uint32_t manual_until_ms;
    uint32_t last_action_ms;
    bool combo_fired;
    bool suppress_ok_release; /* отпускание OK, которым вошли в edit */
    menu_button_state_t button[MENU_BTN_COUNT];
    bool seen;
} menu_t;

typedef struct {
    menu_state_t state;
    menu_item_t selected;
    int16_t setpoint_x10;
    int16_t draft_x10;
    bool manual_active;    /* запрос manual; защиты перекрывает app-слой */
    bool save_event;       /* в этом цикле: записать setpoint в NVS/Flash */
    bool manual_event;     /* manual включился/выключился в этом цикле */
    bool redraw_needed;
    bool fault_visible;    /* FAULT показывается в любом состоянии меню */
} menu_out_t;

void menu_init(menu_t *s, int16_t saved_setpoint_x10);
/* raw_mask: биты MENU_MASK(...), 1 = кнопка нажата после приведения полярности
   вызывающим кодом. fault только отображается и manual не прячет. */
bool menu_poll(menu_t *s, const menu_cfg_t *cfg, uint32_t raw_mask,
               bool fault, uint32_t now_ms, menu_out_t *out);
#endif
