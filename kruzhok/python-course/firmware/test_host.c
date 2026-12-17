#include "uart_proto.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
int main(void) {
    char buf[16]; line_rx_t rx; line_rx_init(&rx, buf, sizeof buf);
    const char *s = "LED_OFF\r\n"; int r = 0;
    for (const char *p = s; *p; p++) r = line_rx_push(&rx, *p);
    assert(r == 1 && strcmp(buf, "LED_OFF") == 0);
    char tx[64]; int n = format_telemetry_json(tx, sizeof tx, 12500, 45);
    assert(n > 0 && strcmp(tx, "{\"i_ma\":12500,\"t\":45}\n") == 0);
    char tiny[8]; assert(format_telemetry_json(tiny, sizeof tiny, 12500, 45) == -1);
    puts("host tests OK"); return 0;
}
