/* ring_buffer.h -- объявления кольцевого буфера модуля 42. */
#ifndef RING_BUFFER_H
#define RING_BUFFER_H

#include <stdint.h>

typedef struct {
    uint8_t *buf;
    uint32_t capacity;
    volatile uint32_t head;
    volatile uint32_t tail;
    uint32_t dropped;
} ring_buffer_t;

void rb_init(ring_buffer_t *rb, uint8_t *storage, uint32_t capacity);
uint32_t rb_count(const ring_buffer_t *rb);
uint32_t rb_free(const ring_buffer_t *rb);
int rb_push(ring_buffer_t *rb, uint8_t byte);
uint32_t rb_write(ring_buffer_t *rb, const uint8_t *data, uint32_t len);
int rb_pop(ring_buffer_t *rb, uint8_t *byte);
uint32_t rb_read(ring_buffer_t *rb, uint8_t *data, uint32_t len);

#endif
