/*
 * Скелет bootloader для Nucleo-G474RE, карта boot_config.h.
 * Board hooks задаёт проект: тактирование, безопасные выходы, UART
 * восстановления и watchdog. Это не готовая прошивка: SystemClock,
 * пины и политика recovery зависят от платы.
 */
#include <stdbool.h>
#include <stdint.h>

#include "boot_config.h"
#include "bootinfo.h"
#include "flash_g474.h"
#include "stm32g4xx_hal.h"

extern void board_clock_init(void);
extern void board_outputs_safe(void);
extern void board_recovery_mode(void); /* не возвращается */
extern void board_watchdog_start(void);
extern void board_watchdog_feed(void);

static void jump_to_app(unsigned slot)
{
    uint32_t base = slot == 0U ? SLOT_A_ADDR : SLOT_B_ADDR;
    uint32_t msp = *(const volatile uint32_t *)(uintptr_t)base;
    uint32_t reset = *(const volatile uint32_t *)(uintptr_t)(base + 4U);

    __disable_irq();
    SysTick->CTRL = 0U;
    SysTick->LOAD = 0U;
    SysTick->VAL = 0U;
    for (unsigned i = 0U; i < 8U; i++) {
        NVIC->ICER[i] = 0xFFFFFFFFUL; /* запретить прерывания */
        NVIC->ICPR[i] = 0xFFFFFFFFUL; /* сбросить pending */
    }
    (void)HAL_RCC_DeInit();
    (void)HAL_DeInit();

    /* VTOR до смены MSP: база слота выровнена на страницу 2 KiB,
     * этого достаточно для таблицы векторов приложения. */
    SCB->VTOR = base;
    __DSB();
    __ISB();
    __set_MSP(msp);
    ((void (*)(void))(uintptr_t)reset)();

    board_recovery_mode();
}

int main(void)
{
    (void)HAL_Init();
    board_clock_init();
    board_outputs_safe();

    /* IWDG после запуска остановить нельзя. Если bootloader его
     * включил, приложение обязано кормить его с первых строк и
     * период обязан покрывать проверку CRC и старт приложения. */
    board_watchdog_start();

    if (!flash_g474_dual_bank_active()) {
        /* Карта модуля рассчитана на DBANK=1. При DBANK=0 страница
         * 4 KiB и адреса/номера страниц другие: не гадаем, recovery. */
        board_recovery_mode();
    }

    bootinfo_t info;
    if (flash_g474_read_bootinfo(&info) < 0) {
        board_recovery_mode();
    }

    bool image_ok[2] = {
        flash_g474_image_ok(0U, &info),
        flash_g474_image_ok(1U, &info),
    };
    board_watchdog_feed();

    boot_decision_t decision = bootinfo_decide(&info, image_ok);
    if (decision.write_back &&
        !flash_g474_write_bootinfo(&decision.next)) {
        /* Не смогли записать попытку/откат: pending без учёта попыток
         * запускать нельзя, иначе битый образ зациклится навсегда. */
        board_recovery_mode();
    }
    if (decision.kind == BOOT_DECISION_RECOVERY) {
        board_recovery_mode();
    }

    board_watchdog_feed();
    jump_to_app(decision.slot);
    board_recovery_mode();
    return 0;
}
