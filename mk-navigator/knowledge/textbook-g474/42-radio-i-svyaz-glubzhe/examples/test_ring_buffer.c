/* test_ring_buffer.c -- хост-тест кольцевого буфера модуля 42. */
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include "ring_buffer.h"

int main(void)
{
    uint8_t storage[8];
    ring_buffer_t rb;
    rb_init(&rb, storage, sizeof storage);
    uint8_t b;

    assert(rb_pop(&rb, &b) == 0);              /* пустой */
    assert(rb_write(&rb, (const uint8_t *)"abc", 3) == 3);
    assert(rb_count(&rb) == 3 && rb_free(&rb) == 5);
    assert(rb_pop(&rb, &b) && b == 'a');

    /* Заполнение до отказа: лишнее считается в dropped, не теряется молча. */
    assert(rb_write(&rb, (const uint8_t *)"defghi", 6) == 6);
    assert(rb_count(&rb) == 8);
    assert(rb_push(&rb, 'x') == 0 && rb.dropped == 1);

    uint8_t out[8];
    assert(rb_read(&rb, out, sizeof out) == 8);
    assert(memcmp(out, "bcdefghi", 8) == 0);
    assert(rb_count(&rb) == 0);

    /* Много оборотов индексов: порядок сохраняется. */
    for (int round = 0; round < 100; round++) {
        assert(rb_push(&rb, (uint8_t)round));
        assert(rb_pop(&rb, &b) && b == (uint8_t)round);
    }

    printf("test_ring_buffer OK\n");
    return 0;
}
