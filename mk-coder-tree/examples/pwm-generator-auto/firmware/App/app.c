#include "app.h"

/* Безопасное состояние по умолчанию: выходы запрещены. */
void app_init(app_t *app)
{
    app->state = APP_OFF;
    app->outputs_enabled = false;
}

/* Один период управления. Авария действует из любого состояния. */
void app_step(app_t *app, const app_inputs_t *in)
{
    if (in->fault || !in->power_good || !in->inputs_valid) {
        app->state = APP_FAULT;
        app->outputs_enabled = false;
        return;
    }
    switch (app->state) {
    case APP_OFF:
        app->state = APP_READY;
        app->outputs_enabled = false;
        break;
    case APP_READY:
        if (in->owner_enable) {
            app->state = APP_RUN;
            app->outputs_enabled = true;
        } else {
            app->outputs_enabled = false;
        }
        break;
    case APP_RUN:
        if (!in->owner_enable) {
            app->state = APP_READY;
            app->outputs_enabled = false;
        }
        break;
    case APP_FAULT:
        /* Из аварии сами не выходим: нужен явный сброс. */
        app->outputs_enabled = false;
        break;
    }
}

/* Сброс аварии только когда причина ушла и владелец не держит включение. */
void app_reset_fault(app_t *app, const app_inputs_t *in)
{
    if (app->state == APP_FAULT && !in->fault && in->power_good &&
        in->inputs_valid && !in->owner_enable) {
        app->state = APP_OFF;
        app->outputs_enabled = false;
    }
}
