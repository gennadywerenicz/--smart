#include "menu.h"
#include <stddef.h>

void menu_init(menu_t *s, int16_t saved_setpoint_x10)
{
    if (!s) return;
    *s = (menu_t){0};
    s->state = MENU_VIEW;
    s->selected = MENU_ITEM_SETPOINT;
    s->setpoint_x10 = saved_setpoint_x10;
    s->draft_x10 = saved_setpoint_x10;
}

static int16_t clamp_sp(const menu_cfg_t *cfg, int32_t v)
{
    if (v < cfg->setpoint_min_x10) return cfg->setpoint_min_x10;
    if (v > cfg->setpoint_max_x10) return cfg->setpoint_max_x10;
    return (int16_t)v;
}

typedef struct {
    bool pressed[MENU_BTN_COUNT];  /* устойчивое нажатие в этом цикле */
    bool released[MENU_BTN_COUNT];
    bool long_pressed[MENU_BTN_COUNT];
    bool repeat[MENU_BTN_COUNT];
    bool stable[MENU_BTN_COUNT];
} button_events_t;

static void poll_buttons(menu_t *s, const menu_cfg_t *cfg, uint32_t raw_mask,
                         uint32_t now_ms, button_events_t *ev)
{
    *ev = (button_events_t){0};
    for (int i = 0; i < MENU_BTN_COUNT; i++) {
        menu_button_state_t *b = &s->button[i];
        bool raw = (raw_mask & MENU_MASK(i)) != 0;
        if (!s->seen) {
            b->candidate_pressed = raw;
            b->stable_pressed = raw;
            b->candidate_since_ms = now_ms;
            b->pressed_since_ms = now_ms;
        } else if (raw != b->candidate_pressed) {
            b->candidate_pressed = raw;
            b->candidate_since_ms = now_ms;
        } else if (raw != b->stable_pressed &&
                   (uint32_t)(now_ms - b->candidate_since_ms) >=
                       cfg->debounce_ms) {
            b->stable_pressed = raw;
            if (raw) {
                b->pressed_since_ms = now_ms;
                b->last_repeat_ms = now_ms;
                b->long_fired = false;
                ev->pressed[i] = true;
            } else {
                ev->released[i] = true;
            }
        }
        ev->stable[i] = b->stable_pressed;
        if (b->stable_pressed && !b->long_fired &&
            (uint32_t)(now_ms - b->pressed_since_ms) >= cfg->long_press_ms) {
            b->long_fired = true;
            b->last_repeat_ms = now_ms;
            ev->long_pressed[i] = true;
        } else if (b->stable_pressed && b->long_fired && cfg->repeat_ms > 0 &&
                   (uint32_t)(now_ms - b->last_repeat_ms) >= cfg->repeat_ms) {
            b->last_repeat_ms = now_ms;
            ev->repeat[i] = true;
        }
    }
    s->seen = true;
}

bool menu_poll(menu_t *s, const menu_cfg_t *cfg, uint32_t raw_mask,
               bool fault, uint32_t now_ms, menu_out_t *out)
{
    if (!out) return false;
    *out = (menu_out_t){0};
    if (!s || !cfg || cfg->setpoint_min_x10 > cfg->setpoint_max_x10)
        return false;
    s->setpoint_x10 = clamp_sp(cfg, s->setpoint_x10);

    button_events_t ev;
    poll_buttons(s, cfg, raw_mask, now_ms, &ev);
    bool action = false;

    /* Manual сам заканчивается по времени, даже если меню в другом состоянии. */
    if (s->manual_active &&
        (int32_t)(now_ms - s->manual_until_ms) >= 0) {
        s->manual_active = false;
        out->manual_event = true;
        if (s->state == MENU_MANUAL) s->state = MENU_VIEW;
        action = true;
    }

    /* Комбинация UP+DOWN: cancel/back. Срабатывает один раз на удержание. */
    bool combo = ev.stable[MENU_BTN_UP] && ev.stable[MENU_BTN_DOWN];
    if (combo && !s->combo_fired) {
        s->combo_fired = true;
        if (s->state == MENU_EDIT_SETPOINT) {
            s->draft_x10 = s->setpoint_x10; /* cancel: draft не применяется */
            s->state = MENU_VIEW;
        } else if (s->state == MENU_MANUAL) {
            s->manual_active = false;
            out->manual_event = true;
            s->state = MENU_VIEW;
        }
        action = true;
    } else if (!combo) {
        s->combo_fired = false;
    }

    if (!combo) {
        if (s->state == MENU_VIEW) {
            if (ev.pressed[MENU_BTN_UP] || ev.pressed[MENU_BTN_DOWN]) {
                int dir = ev.pressed[MENU_BTN_UP] ? -1 : 1;
                int next = (int)s->selected + dir;
                if (next < 0) next = MENU_ITEM_COUNT - 1;
                if (next >= MENU_ITEM_COUNT) next = 0;
                s->selected = (menu_item_t)next;
                action = true;
            }
            if (ev.pressed[MENU_BTN_OK] || ev.long_pressed[MENU_BTN_OK]) {
                if (s->selected == MENU_ITEM_SETPOINT) {
                    s->draft_x10 = s->setpoint_x10;
                    s->state = MENU_EDIT_SETPOINT;
                    s->suppress_ok_release = true;
                    s->button[MENU_BTN_OK].long_fired = true;
                } else {
                    s->manual_active = true;
                    s->manual_until_ms = now_ms + cfg->manual_duration_ms;
                    s->state = MENU_MANUAL;
                    out->manual_event = true;
                }
                action = true;
            }
        } else if (s->state == MENU_EDIT_SETPOINT) {
            int32_t delta = 0;
            if (ev.pressed[MENU_BTN_UP]) delta += cfg->setpoint_step_x10;
            if (ev.pressed[MENU_BTN_DOWN]) delta -= cfg->setpoint_step_x10;
            if (ev.repeat[MENU_BTN_UP]) delta += cfg->setpoint_long_step_x10;
            if (ev.repeat[MENU_BTN_DOWN]) delta -= cfg->setpoint_long_step_x10;
            if (delta != 0) {
                s->draft_x10 = clamp_sp(cfg, (int32_t)s->draft_x10 + delta);
                action = true;
            }
            if (ev.long_pressed[MENU_BTN_OK]) {
                s->suppress_ok_release = false;
                s->draft_x10 = s->setpoint_x10; /* длинный OK = cancel */
                s->state = MENU_VIEW;
                action = true;
            } else if (ev.released[MENU_BTN_OK] &&
                       (!s->button[MENU_BTN_OK].long_fired ||
                        s->suppress_ok_release)) {
                if (s->suppress_ok_release) {
                    s->suppress_ok_release = false;
                } else {
                /* Save по отпусканию короткого OK; длинный OK выше — cancel.
                   Событие отдаётся слою хранения:
                   запись в NVS/Flash не делается на каждое изменение draft. */
                s->setpoint_x10 = s->draft_x10;
                out->save_event = true;
                s->state = MENU_VIEW;
                action = true;
                }
            }
        } else if (s->state == MENU_MANUAL) {
            if (ev.pressed[MENU_BTN_OK]) {
                s->manual_active = false;
                out->manual_event = true;
                s->state = MENU_VIEW;
                action = true;
            }
        }
    }

    if (action) s->last_action_ms = now_ms;
    if (s->state == MENU_EDIT_SETPOINT && cfg->edit_timeout_ms > 0 &&
        (uint32_t)(now_ms - s->last_action_ms) >= cfg->edit_timeout_ms) {
        s->draft_x10 = s->setpoint_x10; /* таймаут редактирования = cancel */
        s->state = MENU_VIEW;
        action = true;
    }

    out->state = s->state;
    out->selected = s->selected;
    out->setpoint_x10 = s->setpoint_x10;
    out->draft_x10 = s->draft_x10;
    out->manual_active = s->manual_active;
    out->redraw_needed = action;
    out->fault_visible = fault; /* FAULT виден и в edit, и в manual */
    return true;
}
