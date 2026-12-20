#include "memory_pool.h"

bool memory_pool_init(memory_pool_t *pool, void *storage,
                      int32_t *next, size_t block_size, size_t block_count)
{
    if (pool == NULL || storage == NULL || next == NULL ||
        block_size == 0u || block_count == 0u) {
        return false;
    }
    pool->storage = (uint8_t *)storage;
    pool->next = next;
    pool->block_size = block_size;
    pool->block_count = block_count;
    pool->free_count = block_count;
    for (size_t i = 0; i < block_count; i++) {
        pool->next[i] = (i + 1u < block_count) ? (int32_t)(i + 1u) : -1;
    }
    pool->free_head = 0;
    return true;
}

void *memory_pool_alloc(memory_pool_t *pool)
{
    if (pool == NULL || pool->free_head < 0) {
        return NULL; /* пул пуст: честный отказ, а не порча памяти */
    }
    int32_t idx = pool->free_head;
    pool->free_head = pool->next[idx];
    pool->next[idx] = -2; /* метка «занят» для отлова double free */
    pool->free_count--;
    return pool->storage + (size_t)idx * pool->block_size;
}

bool memory_pool_free(memory_pool_t *pool, void *ptr)
{
    if (pool == NULL || ptr == NULL) {
        return false;
    }
    uint8_t *p = (uint8_t *)ptr;
    if (p < pool->storage ||
        p >= pool->storage + pool->block_count * pool->block_size) {
        return false; /* чужой указатель */
    }
    size_t offset = (size_t)(p - pool->storage);
    if (offset % pool->block_size != 0u) {
        return false; /* не начало блока */
    }
    int32_t idx = (int32_t)(offset / pool->block_size);
    if (pool->next[idx] != -2) {
        return false; /* блок не был занят: double free */
    }
    pool->next[idx] = pool->free_head;
    pool->free_head = idx;
    pool->free_count++;
    return true;
}
