/* App: логика по состояниям. Драйверов конкретного МК здесь нет. */
#ifndef APP_H
#define APP_H

#include <stdbool.h>

typedef enum {
    APP_OFF = 0,
    APP_READY,
    APP_RUN,
    APP_FAULT
} app_state_t;

typedef struct {
    bool power_good;      /* питание в диапазоне ТЗ */
    bool inputs_valid;    /* все входы достоверны, обрыв не равен нулю */
    bool owner_enable;    /* явное разрешение владельца/состояния */
    bool fault;           /* авария/защита, вне регулятора */
} app_inputs_t;

typedef struct {
    app_state_t state;
    bool outputs_enabled; /* true только в RUN при всех разрешениях */
} app_t;

void app_init(app_t *app);
void app_step(app_t *app, const app_inputs_t *in);
void app_reset_fault(app_t *app, const app_inputs_t *in);

#endif
