#include "storage_choice.h"

storage_choice_t storage_choose(bool survive_power_off,
                                bool small_named_values,
                                bool irreversible)
{
    if (!survive_power_off) {
        return STORAGE_RAM;
    }
    if (irreversible) {
        return STORAGE_EFUSE;
    }
    return small_named_values ? STORAGE_NVS : STORAGE_FILESYSTEM;
}

storage_choice_t sd_interface_choose(bool pretend_to_be_card,
                                     bool need_fast_own_card)
{
    if (pretend_to_be_card) {
        return STORAGE_SPI_SLAVE; /* SDMMC slave у ESP32-S3 нет */
    }
    return need_fast_own_card ? STORAGE_SD_HOST : STORAGE_FILESYSTEM;
}
