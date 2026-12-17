#include "logic_patterns.h"

#include <string.h>

static void eye_set_state(eye_t *eye, eye_state_t state, uint32_t now_ms)
{
    eye->state = state;
    eye->state_since_ms = now_ms;
}

bool eye_init(eye_t *eye, const eye_cfg_t *cfg)
{
    if (eye == NULL || cfg == NULL) {
        return false;
    }
    if (cfg->recover_batt_mv <= cfg->low_batt_mv) {
        return false;
    }
    *eye = (eye_t){0};
    eye->cfg = *cfg;
    eye->state = EYE_SLEEP;
    return true;
}

void eye_on_pir(eye_t *eye, uint32_t now_ms)
{
    if (eye == NULL || eye->state != EYE_SLEEP || eye->low_battery) {
        return;
    }
    eye->pir_count++;
    eye->last_wake_ms = now_ms;
    eye_set_state(eye, EYE_TRAP, now_ms);
}

void eye_set_battery(eye_t *eye, uint16_t battery_mv)
{
    if (eye == NULL) {
        return;
    }
    eye->battery_mv = battery_mv;
    if (!eye->low_battery && battery_mv < eye->cfg.low_batt_mv) {
        eye->low_battery = true;
    } else if (eye->low_battery && battery_mv > eye->cfg.recover_batt_mv) {
        eye->low_battery = false;
    }
}

void eye_loop(eye_t *eye, uint32_t now_ms)
{
    if (eye == NULL) {
        return;
    }
    switch (eye->state) {
    case EYE_SLEEP:
        break;
    case EYE_TRAP:
        if (time_elapsed(now_ms, eye->state_since_ms, 1000u)) {
            eye_set_state(eye, EYE_SEND, now_ms);
        }
        break;
    case EYE_SEND:
        eye_set_state(eye, EYE_SLEEP, now_ms);
        break;
    case EYE_BIND:
        if (time_elapsed(now_ms, eye->state_since_ms, 60000u)) {
            eye_set_state(eye, EYE_SLEEP, now_ms);
        }
        break;
    default:
        eye_set_state(eye, EYE_SLEEP, now_ms);
        break;
    }
}

eye_t *eyes_find(eye_t *eyes, size_t count, uint8_t id)
{
    if (eyes == NULL) {
        return NULL;
    }
    for (size_t i = 0; i < count; ++i) {
        if (eyes[i].cfg.id == id) {
            return &eyes[i];
        }
    }
    return NULL;
}

void byte_ring_init(byte_ring_t *ring)
{
    if (ring == NULL) {
        return;
    }
    memset(ring->buf, 0, sizeof(ring->buf));
    atomic_init(&ring->head, 0u);
    atomic_init(&ring->tail, 0u);
    ring->dropped = 0;
}

bool byte_ring_push(byte_ring_t *ring, uint8_t value)
{
    if (ring == NULL) {
        return false;
    }
    uint32_t head = atomic_load_explicit(&ring->head, memory_order_relaxed);
    uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_acquire);
    if ((uint32_t)(head - tail) >= BYTE_RING_CAPACITY) {
        ring->dropped++;
        return false;
    }
    ring->buf[head & (BYTE_RING_CAPACITY - 1u)] = value;
    atomic_store_explicit(&ring->head, head + 1u, memory_order_release);
    return true;
}

bool byte_ring_pop(byte_ring_t *ring, uint8_t *out)
{
    if (ring == NULL || out == NULL) {
        return false;
    }
    uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_relaxed);
    uint32_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    if (head == tail) {
        return false;
    }
    *out = ring->buf[tail & (BYTE_RING_CAPACITY - 1u)];
    atomic_store_explicit(&ring->tail, tail + 1u, memory_order_release);
    return true;
}

size_t byte_ring_count(const byte_ring_t *ring)
{
    if (ring == NULL) {
        return 0;
    }
    uint32_t head = atomic_load_explicit(&ring->head, memory_order_acquire);
    uint32_t tail = atomic_load_explicit(&ring->tail, memory_order_acquire);
    return (size_t)(head - tail);
}

void byte_stack_init(byte_stack_t *stack)
{
    if (stack != NULL) {
        stack->count = 0;
    }
}

bool byte_stack_push(byte_stack_t *stack, uint8_t value)
{
    if (stack == NULL || stack->count >= BYTE_STACK_CAPACITY) {
        return false;
    }
    stack->buf[stack->count++] = value;
    return true;
}

bool byte_stack_pop(byte_stack_t *stack, uint8_t *out)
{
    if (stack == NULL || out == NULL || stack->count == 0) {
        return false;
    }
    *out = stack->buf[--stack->count];
    return true;
}

bool byte_stack_peek(const byte_stack_t *stack, uint8_t *out)
{
    if (stack == NULL || out == NULL || stack->count == 0) {
        return false;
    }
    *out = stack->buf[stack->count - 1u];
    return true;
}

void debounce_init(debounce_t *debounce, bool initial, uint32_t stable_ms)
{
    if (debounce == NULL) {
        return;
    }
    debounce->stable = initial;
    debounce->candidate = initial;
    debounce->candidate_since_ms = 0;
    debounce->stable_ms = stable_ms;
}

bool debounce_update(debounce_t *debounce, bool raw, uint32_t now_ms)
{
    if (debounce == NULL) {
        return false;
    }
    if (raw != debounce->candidate) {
        debounce->candidate = raw;
        debounce->candidate_since_ms = now_ms;
    }
    if (debounce->candidate != debounce->stable &&
        time_elapsed(now_ms, debounce->candidate_since_ms,
                     debounce->stable_ms)) {
        debounce->stable = debounce->candidate;
    }
    return debounce->stable;
}

bool time_elapsed(uint32_t now_ms, uint32_t start_ms, uint32_t interval_ms)
{
    return (uint32_t)(now_ms - start_ms) >= interval_ms;
}

bool periodic_due(uint32_t now_ms, uint32_t *last_ms, uint32_t period_ms)
{
    if (last_ms == NULL || period_ms == 0) {
        return false;
    }
    if (!time_elapsed(now_ms, *last_ms, period_ms)) {
        return false;
    }
    *last_ms += period_ms;
    return true;
}

bool packet_encode(const packet_t *packet, uint8_t out[PACKET_WIRE_SIZE])
{
    if (packet == NULL || out == NULL) {
        return false;
    }
    out[0] = PACKET_WIRE_VERSION;
    out[1] = packet->from_id;
    out[2] = packet->type;
    out[3] = 0;
    out[4] = (uint8_t)(packet->battery_mv & 0xffu);
    out[5] = (uint8_t)((packet->battery_mv >> 8) & 0xffu);
    out[6] = (uint8_t)(packet->counter & 0xffu);
    out[7] = (uint8_t)((packet->counter >> 8) & 0xffu);
    out[8] = (uint8_t)((packet->counter >> 16) & 0xffu);
    out[9] = (uint8_t)((packet->counter >> 24) & 0xffu);
    return true;
}

bool packet_decode(const uint8_t *data, size_t len, packet_t *out)
{
    if (data == NULL || out == NULL || len < PACKET_WIRE_SIZE) {
        return false;
    }
    if (data[0] != PACKET_WIRE_VERSION) {
        return false;
    }
    out->from_id = data[1];
    out->type = data[2];
    out->battery_mv = (uint16_t)data[4] | ((uint16_t)data[5] << 8);
    out->counter = (uint32_t)data[6] |
                   ((uint32_t)data[7] << 8) |
                   ((uint32_t)data[8] << 16) |
                   ((uint32_t)data[9] << 24);
    return true;
}
