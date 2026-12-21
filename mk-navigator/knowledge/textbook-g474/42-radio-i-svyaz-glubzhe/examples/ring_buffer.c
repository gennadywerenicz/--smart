/* ring_buffer.c -- кольцевой буфер приёма CDC/Ethernet (модуль 42, файл 01).
 * Один производитель (прерывание/DMA-колбэк), один потребитель (задача):
 * без блокировок, если индексы атомарны на платформе; на Cortex-M
 * выровненные uint32 читаются/пишутся атомарно. Переполнение считается,
 * а не молчит: потерянные байты видны диагностике.
 * Проверка: gcc -std=c11 -Wall -Wextra -o /tmp/t42 ring_buffer.c test_ring_buffer.c && /tmp/t42
 */
#include "ring_buffer.h"

void rb_init(ring_buffer_t *rb, uint8_t *storage, uint32_t capacity)
{
    rb->buf = storage;
    rb->capacity = capacity;
    rb->head = 0; /* пишет производитель */
    rb->tail = 0; /* читает потребитель */
    rb->dropped = 0;
}

uint32_t rb_count(const ring_buffer_t *rb)
{
    return rb->head - rb->tail; /* беззнаковая арифметика переживает wrap */
}

uint32_t rb_free(const ring_buffer_t *rb)
{
    return rb->capacity - rb_count(rb);
}

/* Возвращает 1, если байт принят; 0 и счётчик dropped при переполнении. */
int rb_push(ring_buffer_t *rb, uint8_t byte)
{
    if (rb_count(rb) >= rb->capacity) {
        rb->dropped++;
        return 0;
    }
    rb->buf[rb->head % rb->capacity] = byte;
    rb->head++;
    return 1;
}

/* Сколько байт реально записано из блока. */
uint32_t rb_write(ring_buffer_t *rb, const uint8_t *data, uint32_t len)
{
    uint32_t done = 0;
    while (done < len && rb_push(rb, data[done]))
        done++;
    if (done < len)
        rb->dropped += (len - done - 1); /* один уже посчитал rb_push */
    return done;
}

/* Возвращает 1 и байт, или 0 если пусто. */
int rb_pop(ring_buffer_t *rb, uint8_t *byte)
{
    if (rb_count(rb) == 0)
        return 0;
    *byte = rb->buf[rb->tail % rb->capacity];
    rb->tail++;
    return 1;
}

uint32_t rb_read(ring_buffer_t *rb, uint8_t *data, uint32_t len)
{
    uint32_t done = 0;
    while (done < len && rb_pop(rb, &data[done]))
        done++;
    return done;
}
