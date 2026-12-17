#include "flash_g474.h"

#include <string.h>

#include "stm32g4xx_hal.h"

static uint32_t slot_addr(unsigned slot)
{
    return slot == 0U ? SLOT_A_ADDR : SLOT_B_ADDR;
}

bool flash_g474_dual_bank_active(void)
{
    return (FLASH->OPTR & FLASH_OPTR_DBANK) != 0U;
}

static void read_copies(bootinfo_t copies[2])
{
    memcpy(&copies[0], (const void *)BOOTINFO_A_ADDR, sizeof(bootinfo_t));
    memcpy(&copies[1], (const void *)BOOTINFO_B_ADDR, sizeof(bootinfo_t));
}

int flash_g474_read_bootinfo(bootinfo_t *chosen)
{
    bootinfo_t copies[2];
    read_copies(copies);
    return bootinfo_choose(copies, chosen);
}

static bool erase_pages(uint32_t bank, uint32_t first_page, uint32_t pages)
{
    FLASH_EraseInitTypeDef erase = {
        .TypeErase = FLASH_TYPEERASE_PAGES,
        .Banks = bank,
        .Page = first_page,
        .NbPages = pages,
    };
    uint32_t page_error = 0U;
    return HAL_FLASHEx_Erase(&erase, &page_error) == HAL_OK;
}

static bool program_bytes(uint32_t address, const uint8_t *data, size_t len)
{
    /* G474 программирует только doubleword (8 байт). Хвост дополняем
     * 0xFF: это состояние стёртой ячейки, образ от этого не меняется,
     * потому что CRC считается ровно по image_size. */
    for (size_t offset = 0U; offset < len; offset += 8U) {
        uint8_t bytes[8];
        memset(bytes, 0xFF, sizeof(bytes));
        size_t part = len - offset;
        if (part > sizeof(bytes)) {
            part = sizeof(bytes);
        }
        memcpy(bytes, &data[offset], part);
        uint64_t word;
        memcpy(&word, bytes, sizeof(word));
        if (HAL_FLASH_Program(FLASH_TYPEPROGRAM_DOUBLEWORD,
                              address + (uint32_t)offset, word) != HAL_OK) {
            return false;
        }
    }
    return memcmp((const void *)(uintptr_t)address, data, len) == 0;
}

bool flash_g474_write_bootinfo(const bootinfo_t *next)
{
    if (!flash_g474_dual_bank_active() || !bootinfo_is_valid(next)) {
        return false;
    }

    bootinfo_t copies[2];
    bootinfo_t current;
    read_copies(copies);
    int current_index = bootinfo_choose(copies, &current);
    int target_index = current_index == 0 ? 1 : 0;

    bootinfo_t record = *next;
    record.generation = current_index >= 0 ? current.generation + 1U : 1U;
    bootinfo_seal(&record);

    uint32_t address = target_index == 0 ? BOOTINFO_A_ADDR : BOOTINFO_B_ADDR;
    uint32_t page = (address - BOOT_FLASH_BASE) / BOOT_PAGE_SIZE;

    bool ok = HAL_FLASH_Unlock() == HAL_OK;
    if (ok) {
        /* Стираем только целевую копию. Действующая копия остаётся
         * целой до успешной записи и обратного чтения новой. */
        ok = erase_pages(FLASH_BANK_1, page, 1U) &&
             program_bytes(address, (const uint8_t *)&record,
                           sizeof(record));
    }
    if (HAL_FLASH_Lock() != HAL_OK) {
        ok = false;
    }
    return ok;
}

bool flash_g474_mark_valid(void)
{
    bootinfo_t info;
    if (flash_g474_read_bootinfo(&info) < 0) {
        return false;
    }
    if (!bootinfo_mark_valid(&info)) {
        return true; /* уже подтверждён, Flash не изнашиваем */
    }
    return flash_g474_write_bootinfo(&info);
}

bool flash_g474_erase_slot(unsigned slot)
{
    if (!flash_g474_dual_bank_active() || slot > 1U) {
        return false;
    }
    bool ok = HAL_FLASH_Unlock() == HAL_OK;
    if (ok) {
        ok = erase_pages(boot_slot_bank(slot) == 1U ? FLASH_BANK_1
                                                    : FLASH_BANK_2,
                         boot_slot_first_page(slot),
                         boot_slot_page_count());
    }
    if (HAL_FLASH_Lock() != HAL_OK) {
        ok = false;
    }
    return ok;
}

bool flash_g474_write_slot_chunk(unsigned slot, uint32_t offset,
                                 const uint8_t *data, size_t len)
{
    if (!flash_g474_dual_bank_active() || slot > 1U ||
        offset > SLOT_A_SIZE || len > SLOT_A_SIZE - offset ||
        (offset % 8U) != 0U) {
        return false;
    }
    /* Куски OTA в примере по 1024 байта, кроме последнего; смещение
     * поэтому кратно 8. Произвольный некратный кусок сюда не пишем,
     * чтобы не перепрограммировать уже записанный doubleword. */
    bool ok = HAL_FLASH_Unlock() == HAL_OK;
    if (ok) {
        ok = program_bytes(slot_addr(slot) + offset, data, len);
    }
    if (HAL_FLASH_Lock() != HAL_OK) {
        ok = false;
    }
    return ok;
}

static bool vector_ok(unsigned slot, uint32_t image_size)
{
    if (image_size < BOOT_IMAGE_MIN_SIZE) {
        return false;
    }
    uint32_t base = slot_addr(slot);
    uint32_t msp = *(const volatile uint32_t *)(uintptr_t)base;
    uint32_t reset = *(const volatile uint32_t *)(uintptr_t)(base + 4U);

    if ((msp & 7U) != 0U || msp <= BOOT_RAM_BASE || msp > BOOT_RAM_END) {
        return false;
    }
    /* Reset_Handler: Thumb-бит обязателен, адрес внутри этого образа. */
    if ((reset & 1U) == 0U) {
        return false;
    }
    uint32_t reset_addr = reset & ~1UL;
    return reset_addr >= base && reset_addr < base + image_size;
}

bool flash_g474_image_ok(unsigned slot, const bootinfo_t *info)
{
    if (slot > 1U || info->image_size[slot] < BOOT_IMAGE_MIN_SIZE ||
        info->image_size[slot] > SLOT_A_SIZE ||
        !vector_ok(slot, info->image_size[slot])) {
        return false;
    }
    /* CRC ровно по длине образа. Считать весь слот нельзя: стёртый
     * хвост 0xFF зависит от того, сколько страниц стёрли, и такой CRC
     * отправитель образа не воспроизведёт. */
    uint32_t crc = boot_crc32((const void *)(uintptr_t)slot_addr(slot),
                              info->image_size[slot]);
    return crc == info->image_crc32[slot];
}

bool flash_g474_stage_pending(unsigned slot, uint32_t image_size,
                              uint32_t image_crc32, uint32_t image_version)
{
    bootinfo_t info;
    if (flash_g474_read_bootinfo(&info) < 0 ||
        !bootinfo_stage_pending(&info, slot, image_size, image_crc32,
                                image_version)) {
        return false;
    }
    if (!flash_g474_image_ok(slot, &info)) {
        return false;
    }
    return flash_g474_write_bootinfo(&info);
}
