/*
 * Скелет стороны приложения: OTA по UART на стенде Nucleo, без внешней
 * Flash. Образ пишется кусками сразу в неактивный слот. Обрыв портит
 * только неактивный слот; подтверждённый продолжает запускаться.
 *
 * Транспорт проекта обязан отдавать целые кадры ota_receiver.h и
 * отправлять ACK. Здесь только связка callback-ов с Flash G474 и
 * правило mark-valid после самопроверки, а не первой строкой main.
 */
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#include "bootinfo.h"
#include "flash_g474.h"
#include "ota_receiver.h"
#include "stm32g4xx_hal.h"

extern bool board_self_test(void);
extern void board_outputs_safe(void);
extern void board_watchdog_feed(void);

static bool op_erase(void *ctx, unsigned slot)
{
    (void)ctx;
    board_watchdog_feed();
    bool ok = flash_g474_erase_slot(slot);
    board_watchdog_feed();
    return ok;
}

static bool op_write(void *ctx, unsigned slot, uint32_t offset,
                     const uint8_t *data, size_t len)
{
    (void)ctx;
    bool ok = flash_g474_write_slot_chunk(slot, offset, data, len);
    board_watchdog_feed();
    return ok;
}

static bool op_verify(void *ctx, unsigned slot,
                      const ota_manifest_t *manifest)
{
    (void)ctx;
    bootinfo_t probe;
    bootinfo_init_empty(&probe);
    probe.image_size[slot] = manifest->image_size;
    probe.image_crc32[slot] = manifest->image_crc32;
    bool ok = flash_g474_image_ok(slot, &probe);
    board_watchdog_feed();
    return ok;
}

static bool op_stage(void *ctx, unsigned slot,
                     const ota_manifest_t *manifest)
{
    (void)ctx;
    return flash_g474_stage_pending(slot, manifest->image_size,
                                    manifest->image_crc32,
                                    manifest->image_version);
}

/* Вызывать после инициализации железа и самопроверки: выходы в
 * безопасном состоянии, конфиг читается, датчики отвечают, главный
 * цикл и watchdog живы. Mark-valid первой строкой подтверждает и
 * образ, который зависнет на инициализации периферии. */
bool app_confirm_after_self_test(void)
{
    board_outputs_safe();
    if (!board_self_test()) {
        return false; /* не подтверждаем: bootloader откатится */
    }
    board_watchdog_feed();
    return flash_g474_mark_valid();
}

bool app_ota_begin(ota_receiver_t *rx)
{
    bootinfo_t info;
    if (flash_g474_read_bootinfo(&info) < 0 ||
        info.confirmed_slot == BOOT_SLOT_NONE) {
        return false;
    }
    unsigned target = info.confirmed_slot == 0U ? 1U : 0U;
    ota_ops_t ops = {NULL, op_erase, op_write, op_verify, op_stage};
    ota_receiver_init(rx, &ops, target, info.min_version);
    return true;
}

/* После OTA_STATE_DONE проект сам решает момент перезагрузки:
 * выходы в безопасное состояние, журнал сохранён, питание стабильно. */
void app_reboot_to_pending(void)
{
    board_outputs_safe();
    NVIC_SystemReset();
}
