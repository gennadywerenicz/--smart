#ifndef BOOTINFO_H
#define BOOTINFO_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "boot_config.h"

/*
 * Метаданные загрузки. Чистая логика без HAL: этот файл одинаково
 * собирается на хосте для тестов и в bootloader/app на G474.
 *
 * Две копии лежат на отдельных страницах Flash. Обновление всегда
 * пишет НЕ ту копию, из которой только что прочитали действующее
 * состояние, с generation+1. Стирание обеих копий запрещено: потеря
 * питания в середине записи оставляет вторую копию целой.
 */
#define BOOTINFO_MAGIC   0xB0071AF0UL
#define BOOTINFO_FORMAT  1U
#define BOOT_SLOT_NONE   0xFFU

typedef struct {
    uint32_t magic;
    uint16_t format;
    uint16_t header_size;       /* sizeof(bootinfo_t) */
    uint32_t generation;        /* растёт при каждой записи копии */
    uint8_t confirmed_slot;     /* 0, 1 или BOOT_SLOT_NONE */
    uint8_t pending_slot;       /* слот на испытании или BOOT_SLOT_NONE */
    uint8_t pending_attempts;   /* стартов pending без mark-valid */
    uint8_t last_failed_slot;   /* диагностика, не управление */
    uint32_t image_size[2];     /* точная длина образа, не размер слота */
    uint32_t image_crc32[2];    /* CRC32 ровно image_size байт */
    uint32_t image_version[2];  /* монотонная версия, например 0x00010203 */
    uint32_t min_version;       /* антиоткат после подтверждения */
    uint32_t flags;             /* зарезервировано, писать 0 */
    uint32_t reserved[3];
    uint32_t crc32;             /* CRC32 всех полей до этого */
} bootinfo_t;

_Static_assert(sizeof(bootinfo_t) == 64U, "bootinfo layout is fixed");
_Static_assert((sizeof(bootinfo_t) % 8U) == 0U, "doubleword writes");

typedef enum {
    BOOT_DECISION_RUN_CONFIRMED = 0,
    BOOT_DECISION_RUN_PENDING,
    BOOT_DECISION_ROLLBACK,      /* pending исчерпал попытки/битый */
    BOOT_DECISION_RECOVERY       /* запускать нечего, нужен сервис */
} boot_decision_kind_t;

typedef struct {
    boot_decision_kind_t kind;
    uint8_t slot;                /* слот для запуска или BOOT_SLOT_NONE */
    bool write_back;             /* состояние изменилось, записать копию */
    bootinfo_t next;             /* состояние после решения */
} boot_decision_t;

uint32_t boot_crc32(const void *data, size_t len);
uint32_t boot_crc32_update(uint32_t crc, const void *data, size_t len);

void bootinfo_init_empty(bootinfo_t *info);
bool bootinfo_is_valid(const bootinfo_t *info);
void bootinfo_seal(bootinfo_t *info); /* пересчитать crc32 на месте */

/* Выбрать действующую копию. Возвращает индекс 0/1 или -1. */
int bootinfo_choose(const bootinfo_t copies[2], bootinfo_t *chosen);

/*
 * Решение bootloader перед прыжком.
 * image_ok[slot] bootloader вычисляет сам: длина в границах слота,
 * CRC ровно image_size байт, вектор MSP/Reset разумен, при включённой
 * проверке подписи — подпись верна. Чистая логика сюда не ходит во Flash.
 */
boot_decision_t bootinfo_decide(const bootinfo_t *info,
                                const bool image_ok[2]);

/* OTA успешно записал неактивный слот: поставить его на испытание. */
bool bootinfo_stage_pending(bootinfo_t *info, unsigned slot,
                            uint32_t image_size, uint32_t image_crc32,
                            uint32_t image_version);

/* Приложение прошло самопроверку: pending становится confirmed. */
bool bootinfo_mark_valid(bootinfo_t *info);

#endif
