#include <assert.h>
#include <stdio.h>
#include "../App/app.h"

int main(void)
{
    app_t app;
    app_inputs_t in = {true, true, false, false};
    app_init(&app);
    assert(app.state == APP_OFF && !app.outputs_enabled);
    app_step(&app, &in);
    assert(app.state == APP_READY && !app.outputs_enabled);
    in.owner_enable = true;
    app_step(&app, &in);
    assert(app.state == APP_RUN && app.outputs_enabled);
    in.fault = true;
    app_step(&app, &in);
    assert(app.state == APP_FAULT && !app.outputs_enabled);
    in.fault = false;
    app_step(&app, &in);
    assert(app.state == APP_FAULT); /* сама авария не сбрасывается */
    in.owner_enable = false;
    app_reset_fault(&app, &in);
    assert(app.state == APP_OFF);
    in.inputs_valid = false; /* обрыв входа не равен нулю величины */
    app_step(&app, &in);
    assert(app.state == APP_FAULT && !app.outputs_enabled);
    printf("host tests OK\n");
    return 0;
}
