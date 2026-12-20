#ifndef G474_BUS_MAP_H
#define G474_BUS_MAP_H

#include <stdint.h>

/* Учебная классификация диапазонов STM32G474RE из раздела 06.
 * Это не замена RM0440: наличие периферии зависит от корпуса,
 * а reserved-дыры внутри широких областей здесь не детализированы. */
typedef enum {
    G474_REGION_BOOT_ALIAS = 0,
    G474_REGION_FLASH,
    G474_REGION_CCM_BASE,
    G474_REGION_SRAM1,
    G474_REGION_SRAM2,
    G474_REGION_CCM_ALIAS,
    G474_REGION_APB1,
    G474_REGION_APB2,
    G474_REGION_AHB1,
    G474_REGION_AHB2_GPIO,
    G474_REGION_AHB2_ANALOG,
    G474_REGION_EXTERNAL,
    G474_REGION_FSMC_QSPI_REGS,
    G474_REGION_PPB,
    G474_REGION_RESERVED_OR_OTHER
} g474_region_t;

g474_region_t g474_classify_address(uint32_t address);

/* DMA в CCM G474 допустим через alias после SRAM2, но не по базовому
 * адресу 0x10000000. Функция проверяет только адресную область. */
int g474_dma_address_plausible(uint32_t address);

#endif
