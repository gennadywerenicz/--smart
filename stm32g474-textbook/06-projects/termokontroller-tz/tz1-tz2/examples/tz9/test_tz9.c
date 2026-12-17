#include "can_app_logic.h"
#include <assert.h>
#include <stdio.h>

int main(void)
{
    can_data_t in = {554, 550, 45, 0, CAN_STATUS_RUN, 7}, out;
    uint8_t frame[8];
    assert(can_encode_data(&in, frame));
    assert(can_decode_data(frame, 8, &out));
    assert(out.temp_x10 == 554 && out.heater_pct == 45 && out.counter == 7);
    assert(!can_decode_data(frame, 7, &out)); /* DLC обязан совпадать */
    in.fan_pct = 10;
    assert(!can_encode_data(&in, frame)); /* нагреватель+вентилятор запрещены */

    can_command_t cmd = {CAN_CMD_SET_SETPOINT, 600, 3}, cmd_out;
    uint8_t cframe[4];
    assert(can_encode_command(&cmd, cframe));
    assert(can_decode_command(cframe, 4, &cmd_out));
    assert(cmd_out.value_x10 == 600);
    cmd.value_x10 = 900;
    assert(!can_encode_command(&cmd, cframe)); /* диапазон задания */

    can_freshness_t f = {0};
    assert(!can_freshness_online(&f, 1000, 500));
    can_freshness_rx(&f, 254, 1000);
    can_freshness_rx(&f, 1, 1200); /* потеряны 255 и 0 */
    assert(f.lost_frames == 2);
    assert(can_freshness_online(&f, 1700, 500));
    assert(!can_freshness_online(&f, 1701, 500));

    uint32_t rate = 0, sample = 0;
    /* Kernel 80 МГц: prescaler 10, seg1 13, seg2 2 -> 16 TQ, 500 кбит/с,
       sample point 14/16 = 87,5%. Prescaler 4 дал бы 1,25 Мбит/с. */
    assert(can_bit_timing(80000000u, 10, 13, 2, &rate, &sample));
    assert(rate == 500000u && sample == 875u);
    assert(can_bit_timing(80000000u, 4, 13, 2, &rate, &sample));
    assert(rate == 1250000u);
    assert(!can_bit_timing(170000000u, 21, 13, 2, &rate, &sample));
    printf("tz9 tests OK\n");
    return 0;
}
