#ifndef POINTERS_STRUCTS_H
#define POINTERS_STRUCTS_H

#include <stddef.h>
#include <stdint.h>

/* Учебная структура из раздела 05. Раскладка зависит от ABI цели:
 * на 32-битном MCU и 64-битном хосте sizeof/offsetof могут различаться. */
struct wagon {
    uint8_t data[250];
    uint32_t seq;
    struct wagon *next;
};

/* Возвращает число узлов, но не больше limit. Защита от цикла в списке. */
size_t wagon_count_limited(const struct wagon *head, size_t limit);

/* Ищет узел по seq. Возвращает NULL, если не найден за limit шагов. */
struct wagon *wagon_find_limited(struct wagon *head, uint32_t seq,
                                 size_t limit);

#endif
