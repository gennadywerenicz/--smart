#include "logic_patterns.h"

#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

int main(void)
{
    eye_cfg_t cfg = {
        .id = 3,
        .pir_pin = 4,
        .mosfet_pin = 5,
        .low_batt_mv = 2800,
        .recover_batt_mv = 3200,
    };
    eye_t eyes[3];
    for (size_t i = 0; i < 3; ++i) {
        eye_cfg_t c = cfg;
        c.id = (uint8_t)(i + 1u);
        assert(eye_init(&eyes[i], &c));
    }
    assert(eyes_find(eyes, 3, 3) == &eyes[2]);
    assert(eyes_find(eyes, 3, 9) == NULL);
    assert(!eye_init(NULL, &cfg));
    eye_cfg_t bad = cfg;
    bad.recover_batt_mv = bad.low_batt_mv;
    assert(!eye_init(&eyes[0], &bad));

    eye_t *eye = &eyes[2];
    eye_set_battery(eye, 2700);
    assert(eye->low_battery);
    eye_set_battery(eye, 3000);
    assert(eye->low_battery); /* hysteresis */
    eye_set_battery(eye, 3300);
    assert(!eye->low_battery);
    eye_on_pir(eye, 1000);
    assert(eye->state == EYE_TRAP && eye->pir_count == 1);
    eye_loop(eye, 1999);
    assert(eye->state == EYE_TRAP);
    eye_loop(eye, 2000);
    assert(eye->state == EYE_SEND);
    eye_loop(eye, 2001);
    assert(eye->state == EYE_SLEEP);

    byte_ring_t ring;
    byte_ring_init(&ring);
    for (uint32_t i = 0; i < BYTE_RING_CAPACITY; ++i) {
        assert(byte_ring_push(&ring, (uint8_t)i));
    }
    assert(byte_ring_count(&ring) == BYTE_RING_CAPACITY); /* all N slots */
    assert(!byte_ring_push(&ring, 0xaa));
    assert(ring.dropped == 1);
    for (uint32_t i = 0; i < BYTE_RING_CAPACITY; ++i) {
        uint8_t v = 0;
        assert(byte_ring_pop(&ring, &v));
        assert(v == (uint8_t)i);
    }
    uint8_t v = 0;
    assert(!byte_ring_pop(&ring, &v));

    /* Counter wraparound: head/tail near UINT32_MAX. */
    atomic_store(&ring.head, UINT32_MAX - 1u);
    atomic_store(&ring.tail, UINT32_MAX - 1u);
    assert(byte_ring_push(&ring, 0x11));
    assert(byte_ring_push(&ring, 0x22));
    assert(byte_ring_count(&ring) == 2);
    assert(byte_ring_pop(&ring, &v) && v == 0x11);
    assert(byte_ring_pop(&ring, &v) && v == 0x22);
    assert(byte_ring_count(&ring) == 0);

    byte_stack_t stack;
    byte_stack_init(&stack);
    assert(!byte_stack_pop(&stack, &v));
    for (uint32_t i = 0; i < BYTE_STACK_CAPACITY; ++i) {
        assert(byte_stack_push(&stack, (uint8_t)i));
    }
    assert(!byte_stack_push(&stack, 0xaa));
    assert(byte_stack_peek(&stack, &v) && v == BYTE_STACK_CAPACITY - 1u);
    assert(byte_stack_pop(&stack, &v) && v == BYTE_STACK_CAPACITY - 1u);

    debounce_t debounce;
    debounce_init(&debounce, false, 50);
    assert(!debounce_update(&debounce, true, 1000));
    assert(!debounce_update(&debounce, false, 1020)); /* bounce */
    assert(!debounce_update(&debounce, true, 1030));
    assert(!debounce_update(&debounce, true, 1079));
    assert(debounce_update(&debounce, true, 1080));

    assert(time_elapsed(10u, UINT32_MAX - 49u, 60u));
    assert(!time_elapsed(9u, UINT32_MAX - 49u, 60u));
    uint32_t last = UINT32_MAX - 9u;
    assert(periodic_due(0u, &last, 10u));
    assert(last == 0u);

    packet_t packet = {.from_id = 7, .type = 1, .battery_mv = 0x1234,
                       .counter = 0x89abcdefu};
    uint8_t wire[PACKET_WIRE_SIZE];
    assert(packet_encode(&packet, wire));
    const uint8_t expected[PACKET_WIRE_SIZE] = {
        1, 7, 1, 0, 0x34, 0x12, 0xef, 0xcd, 0xab, 0x89,
    };
    assert(memcmp(wire, expected, sizeof(wire)) == 0);
    packet_t decoded;
    assert(packet_decode(wire, sizeof(wire), &decoded));
    assert(decoded.from_id == 7 && decoded.type == 1);
    assert(decoded.battery_mv == 0x1234 && decoded.counter == 0x89abcdefu);
    assert(!packet_decode(wire, sizeof(wire) - 1u, &decoded));

    puts("logic patterns tests passed");
    return 0;
}
