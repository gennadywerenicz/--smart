#include "bootinfo.h"

#include <string.h>

/* CRC-32/ISO-HDLC (полином 0xEDB88320), как zlib.crc32. Это проверка
 * целостности от случайной порчи, а не подлинности: подделать CRC
 * может любой. Подлинность даёт только подпись образа. */
uint32_t boot_crc32_update(uint32_t crc, const void *data, size_t len)
{
    const uint8_t *p = (const uint8_t *)data;
    crc = ~crc;
    for (size_t i = 0; i < len; i++) {
        crc ^= p[i];
        for (unsigned bit = 0; bit < 8U; bit++) {
            uint32_t mask = (uint32_t)(-(int32_t)(crc & 1U));
            crc = (crc >> 1) ^ (0xEDB88320UL & mask);
        }
    }
    return ~crc;
}

uint32_t boot_crc32(const void *data, size_t len)
{
    return boot_crc32_update(0U, data, len);
}

void bootinfo_init_empty(bootinfo_t *info)
{
    memset(info, 0, sizeof(*info));
    info->magic = BOOTINFO_MAGIC;
    info->format = BOOTINFO_FORMAT;
    info->header_size = (uint16_t)sizeof(*info);
    info->confirmed_slot = BOOT_SLOT_NONE;
    info->pending_slot = BOOT_SLOT_NONE;
    info->last_failed_slot = BOOT_SLOT_NONE;
    bootinfo_seal(info);
}

void bootinfo_seal(bootinfo_t *info)
{
    info->crc32 = 0U;
    info->crc32 = boot_crc32(info, offsetof(bootinfo_t, crc32));
}

static bool slot_field_ok(uint8_t slot)
{
    return slot == 0U || slot == 1U || slot == BOOT_SLOT_NONE;
}

bool bootinfo_is_valid(const bootinfo_t *info)
{
    if (info == NULL || info->magic != BOOTINFO_MAGIC ||
        info->format != BOOTINFO_FORMAT ||
        info->header_size != sizeof(*info)) {
        return false;
    }
    if (!slot_field_ok(info->confirmed_slot) ||
        !slot_field_ok(info->pending_slot) ||
        !slot_field_ok(info->last_failed_slot)) {
        return false;
    }
    if (info->pending_slot != BOOT_SLOT_NONE &&
        info->pending_slot == info->confirmed_slot) {
        return false;
    }
    for (unsigned i = 0; i < 2U; i++) {
        if (info->image_size[i] > SLOT_A_SIZE) {
            return false;
        }
    }
    bootinfo_t copy = *info;
    copy.crc32 = 0U;
    return boot_crc32(&copy, offsetof(bootinfo_t, crc32)) == info->crc32;
}

/* Серийное сравнение поколений: корректно и через переполнение uint32,
 * пока копии отличаются меньше чем на 2^31 записей. */
static bool generation_newer(uint32_t a, uint32_t b)
{
    return (int32_t)(a - b) > 0;
}

int bootinfo_choose(const bootinfo_t copies[2], bootinfo_t *chosen)
{
    bool ok0 = bootinfo_is_valid(&copies[0]);
    bool ok1 = bootinfo_is_valid(&copies[1]);
    int index = -1;

    if (ok0 && ok1) {
        index = generation_newer(copies[1].generation,
                                 copies[0].generation) ? 1 : 0;
    } else if (ok0) {
        index = 0;
    } else if (ok1) {
        index = 1;
    }

    if (index >= 0 && chosen != NULL) {
        *chosen = copies[index];
    }
    return index;
}

boot_decision_t bootinfo_decide(const bootinfo_t *info,
                                const bool image_ok[2])
{
    boot_decision_t d;
    memset(&d, 0, sizeof(d));
    d.kind = BOOT_DECISION_RECOVERY;
    d.slot = BOOT_SLOT_NONE;
    d.next = *info;

    if (info->pending_slot != BOOT_SLOT_NONE) {
        unsigned p = info->pending_slot;
        if (image_ok[p] && info->pending_attempts < BOOT_MAX_ATTEMPTS) {
            /* Счётчик попыток растёт только у pending. Подтверждённый
             * слот не переписывает bootinfo при каждой загрузке,
             * иначе страница изнашивается обычным включением питания. */
            d.kind = BOOT_DECISION_RUN_PENDING;
            d.slot = (uint8_t)p;
            d.next.pending_attempts++;
            d.write_back = true;
            return d;
        }

        /* Pending битый или не сказал mark-valid за BOOT_MAX_ATTEMPTS
         * стартов: откат на последний подтверждённый образ. Это
         * единственное исключение из антиотката min_version. */
        d.next.last_failed_slot = (uint8_t)p;
        d.next.pending_slot = BOOT_SLOT_NONE;
        d.next.pending_attempts = 0U;
        d.write_back = true;
        if (info->confirmed_slot != BOOT_SLOT_NONE &&
            image_ok[info->confirmed_slot]) {
            d.kind = BOOT_DECISION_ROLLBACK;
            d.slot = info->confirmed_slot;
        }
        return d;
    }

    if (info->confirmed_slot != BOOT_SLOT_NONE &&
        image_ok[info->confirmed_slot]) {
        d.kind = BOOT_DECISION_RUN_CONFIRMED;
        d.slot = info->confirmed_slot;
    }
    return d;
}

bool bootinfo_stage_pending(bootinfo_t *info, unsigned slot,
                            uint32_t image_size, uint32_t image_crc32,
                            uint32_t image_version)
{
    if (slot > 1U || image_size < BOOT_IMAGE_MIN_SIZE ||
        image_size > SLOT_A_SIZE) {
        return false;
    }
    if (info->confirmed_slot == slot) {
        return false; /* активный слот не перезаписывают */
    }
    if (image_version < info->min_version) {
        return false; /* антиоткат: старую версию не ставим */
    }
    info->image_size[slot] = image_size;
    info->image_crc32[slot] = image_crc32;
    info->image_version[slot] = image_version;
    info->pending_slot = (uint8_t)slot;
    info->pending_attempts = 0U;
    return true;
}

bool bootinfo_mark_valid(bootinfo_t *info)
{
    if (info->pending_slot == BOOT_SLOT_NONE) {
        return false; /* уже подтверждён: лишняя запись во Flash не нужна */
    }
    unsigned p = info->pending_slot;
    info->confirmed_slot = (uint8_t)p;
    info->pending_slot = BOOT_SLOT_NONE;
    info->pending_attempts = 0U;
    if (info->image_version[p] > info->min_version) {
        info->min_version = info->image_version[p];
    }
    return true;
}
