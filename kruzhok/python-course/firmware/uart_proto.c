#include "uart_proto.h"
#include <stdio.h>
int format_telemetry_json(char *out, size_t cap, int32_t current_ma, int32_t temp_c) {
    int n = snprintf(out, cap, "{\"i_ma\":%ld,\"t\":%ld}\n",
                     (long)current_ma, (long)temp_c);
    return (n < 0 || (size_t)n >= cap) ? -1 : n; /* -1: не влезло в буфер */
}
