#ifndef FLASH_G474_H
#define FLASH_G474_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "bootinfo.h"

/* Целевые операции Flash для G474RE в dual-bank карте boot_config.h.
 * Все функции возвращают false при любой ошибке HAL и всегда пытаются
 * снова закрыть Flash. Ошибки не глотаются. */
bool flash_g474_dual_bank_active(void);

int flash_g474_read_bootinfo(bootinfo_t *chosen); /* индекс копии или -1 */
bool flash_g474_write_bootinfo(const bootinfo_t *next);
bool flash_g474_mark_valid(void);

bool flash_g474_erase_slot(unsigned slot);
bool flash_g474_write_slot_chunk(unsigned slot, uint32_t offset,
                                 const uint8_t *data, size_t len);
bool flash_g474_image_ok(unsigned slot, const bootinfo_t *info);
bool flash_g474_stage_pending(unsigned slot, uint32_t image_size,
                              uint32_t image_crc32, uint32_t image_version);

#endif
