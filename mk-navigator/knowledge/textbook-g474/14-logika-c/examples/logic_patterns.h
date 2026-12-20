#pragma once

#include <stdatomic.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef enum {
    EYE_SLEEP = 0,
    EYE_TRAP,
    EYE_SEND,
    EYE_BIND,
} eye_state_t;

typedef struct {
    uint8_t id;
    uint8_t pir_pin;
    uint8_t mosfet_pin;
    uint16_t low_batt_mv;
    uint16_t recover_batt_mv;
} eye_cfg_t;

typedef struct {
    eye_cfg_t cfg;
    eye_state_t state;
    uint16_t battery_mv;
    bool low_battery;
    uint32_t pir_count;
    uint32_t last_wake_ms;
    uint32_t state_since_ms;
} eye_t;

bool eye_init(eye_t *eye, const eye_cfg_t *cfg);
void eye_on_pir(eye_t *eye, uint32_t now_ms);
void eye_set_battery(eye_t *eye, uint16_t battery_mv);
void eye_loop(eye_t *eye, uint32_t now_ms);
eye_t *eyes_find(eye_t *eyes, size_t count, uint8_t id);

#define BYTE_RING_CAPACITY 32u
_Static_assert((BYTE_RING_CAPACITY & (BYTE_RING_CAPACITY - 1u)) == 0u,
               "ring capacity must be power of two");

typedef struct {
    uint8_t buf[BYTE_RING_CAPACITY];
    _Atomic uint32_t head;
    _Atomic uint32_t tail;
    uint32_t dropped;
} byte_ring_t;

void byte_ring_init(byte_ring_t *ring);
bool byte_ring_push(byte_ring_t *ring, uint8_t value);
bool byte_ring_pop(byte_ring_t *ring, uint8_t *out);
size_t byte_ring_count(const byte_ring_t *ring);

#define BYTE_STACK_CAPACITY 16u

typedef struct {
    uint8_t buf[BYTE_STACK_CAPACITY];
    size_t count;
} byte_stack_t;

void byte_stack_init(byte_stack_t *stack);
bool byte_stack_push(byte_stack_t *stack, uint8_t value);
bool byte_stack_pop(byte_stack_t *stack, uint8_t *out);
bool byte_stack_peek(const byte_stack_t *stack, uint8_t *out);

typedef struct {
    bool stable;
    bool candidate;
    uint32_t candidate_since_ms;
    uint32_t stable_ms;
} debounce_t;

void debounce_init(debounce_t *debounce, bool initial, uint32_t stable_ms);
bool debounce_update(debounce_t *debounce, bool raw, uint32_t now_ms);

bool time_elapsed(uint32_t now_ms, uint32_t start_ms, uint32_t interval_ms);
bool periodic_due(uint32_t now_ms, uint32_t *last_ms, uint32_t period_ms);

typedef struct {
    uint8_t from_id;
    uint8_t type;
    uint16_t battery_mv;
    uint32_t counter;
} packet_t;

#define PACKET_WIRE_SIZE 10u
#define PACKET_WIRE_VERSION 1u

bool packet_encode(const packet_t *packet, uint8_t out[PACKET_WIRE_SIZE]);
bool packet_decode(const uint8_t *data, size_t len, packet_t *out);

#ifdef __cplusplus
}
#endif
