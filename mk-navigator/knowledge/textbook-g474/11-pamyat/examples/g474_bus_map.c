#include "g474_bus_map.h"

static int in_range(uint32_t address, uint32_t first, uint32_t last)
{
    return (address >= first) && (address <= last);
}

g474_region_t g474_classify_address(uint32_t address)
{
    if (in_range(address, 0x00000000u, 0x0007FFFFu)) {
        return G474_REGION_BOOT_ALIAS;
    }
    if (in_range(address, 0x08000000u, 0x0807FFFFu)) {
        return G474_REGION_FLASH;
    }
    if (in_range(address, 0x10000000u, 0x10007FFFu)) {
        return G474_REGION_CCM_BASE;
    }
    if (in_range(address, 0x20000000u, 0x20013FFFu)) {
        return G474_REGION_SRAM1;
    }
    if (in_range(address, 0x20014000u, 0x20017FFFu)) {
        return G474_REGION_SRAM2;
    }
    if (in_range(address, 0x20018000u, 0x2001FFFFu)) {
        return G474_REGION_CCM_ALIAS;
    }
    if (in_range(address, 0x40000000u, 0x4000FFFFu)) {
        return G474_REGION_APB1;
    }
    if (in_range(address, 0x40010000u, 0x4001FFFFu)) {
        return G474_REGION_APB2;
    }
    if (in_range(address, 0x40020000u, 0x4002FFFFu)) {
        return G474_REGION_AHB1;
    }
    if (in_range(address, 0x48000000u, 0x4800FFFFu)) {
        return G474_REGION_AHB2_GPIO;
    }
    if (in_range(address, 0x50000000u, 0x5000FFFFu)) {
        return G474_REGION_AHB2_ANALOG;
    }
    if (in_range(address, 0x60000000u, 0x9FFFFFFFu)) {
        return G474_REGION_EXTERNAL;
    }
    if (in_range(address, 0xA0000000u, 0xA0001FFFu)) {
        return G474_REGION_FSMC_QSPI_REGS;
    }
    if (in_range(address, 0xE0000000u, 0xE00FFFFFu)) {
        return G474_REGION_PPB;
    }

    return G474_REGION_RESERVED_OR_OTHER;
}

int g474_dma_address_plausible(uint32_t address)
{
    g474_region_t region = g474_classify_address(address);

    return (region == G474_REGION_SRAM1) ||
           (region == G474_REGION_SRAM2) ||
           (region == G474_REGION_CCM_ALIAS) ||
           (region == G474_REGION_APB1) ||
           (region == G474_REGION_APB2) ||
           (region == G474_REGION_AHB1) ||
           (region == G474_REGION_AHB2_GPIO) ||
           (region == G474_REGION_AHB2_ANALOG) ||
           (region == G474_REGION_EXTERNAL);
}
