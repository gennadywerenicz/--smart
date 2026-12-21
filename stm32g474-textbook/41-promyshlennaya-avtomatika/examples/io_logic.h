/* io_logic.h -- объявления кирпичей модуля 41. См. io_logic.c. */
#ifndef IO_LOGIC_H
#define IO_LOGIC_H

#include <stdint.h>

typedef struct {
    int out;
    int candidate;
    uint32_t since_ms;
    uint32_t stable_ms;
} debounce_t;

void debounce_init(debounce_t *d, int initial, uint32_t stable_ms);
int debounce_update(debounce_t *d, int raw, uint32_t now_ms);

typedef enum {
    LOOP_OK = 0,
    LOOP_UNDERRANGE,
    LOOP_OVERRANGE,
    LOOP_FAIL_LOW,
    LOOP_FAIL_HIGH
} loop_status_t;

int32_t scale_4_20ma(int32_t ma_x100, int32_t lo_milli, int32_t hi_milli,
                     loop_status_t *status);

typedef enum { IL_STOPPED = 0, IL_RUNNING, IL_TRIPPED } il_state_t;
typedef enum {
    TRIP_NONE = 0,
    TRIP_GUARD,
    TRIP_LEVEL,
    TRIP_FAULT
} trip_reason_t;

typedef struct {
    int guard_closed;
    int level_ok;
    int fault;
    int start_cmd;
    int stop_cmd;
    int reset_cmd;
} il_inputs_t;

typedef struct {
    il_state_t state;
    trip_reason_t trip_reason;
} interlock_t;

void interlock_init(interlock_t *s);
il_state_t interlock_update(interlock_t *s, const il_inputs_t *in);

typedef struct {
    uint32_t timeout_ms;
    uint32_t last_kick_ms;
} watchdog_t;

void watchdog_init(watchdog_t *w, uint32_t timeout_ms, uint32_t now_ms);
void watchdog_kick(watchdog_t *w, uint32_t now_ms);
int watchdog_expired(const watchdog_t *w, uint32_t now_ms);

#endif
