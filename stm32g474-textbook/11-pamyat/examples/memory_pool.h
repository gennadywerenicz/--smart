/* Статический пул блоков фиксированного размера.
 * Детерминированная замена malloc для сообщений/пакетов:
 * выделение и освобождение за константное время, фрагментации нет,
 * отказ при пустом пуле предсказуем и проверяется вызывающим.
 * Память пула задаёт вызывающий статическим массивом. */
#ifndef MEMORY_POOL_H
#define MEMORY_POOL_H

#include <stddef.h>
#include <stdint.h>
#include <stdbool.h>

typedef struct {
    uint8_t *storage;     /* массив блоков: block_count * block_size байт */
    size_t block_size;    /* размер блока, выровнен вызывающим под тип */
    size_t block_count;   /* число блоков */
    size_t free_count;    /* сколько блоков свободно сейчас */
    int32_t free_head;    /* индекс первого свободного блока, -1 нет */
    int32_t *next;        /* цепочка свободных: массив на block_count */
} memory_pool_t;

/* Инициализация. storage и next — статические массивы вызывающего.
 * Возвращает false при нулевых размерах или NULL. */
bool memory_pool_init(memory_pool_t *pool, void *storage,
                      int32_t *next, size_t block_size, size_t block_count);

/* Взять блок. NULL, если пул пуст: вызывающий обязан проверить. */
void *memory_pool_alloc(memory_pool_t *pool);

/* Вернуть блок. Чужие указатели и повторное освобождение того же
 * блока — ошибка вызывающего; проверка принадлежности есть,
 * double free ловится только частично (см. тест). */
bool memory_pool_free(memory_pool_t *pool, void *ptr);

static inline size_t memory_pool_free_count(const memory_pool_t *pool)
{
    return pool->free_count;
}

#endif /* MEMORY_POOL_H */
