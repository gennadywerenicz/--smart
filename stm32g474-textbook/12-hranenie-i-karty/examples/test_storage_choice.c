#include <assert.h>
#include <stdio.h>

#include "storage_choice.h"

int main(void)
{
    assert(storage_choose(false, true, false) == STORAGE_RAM);
    assert(storage_choose(true, true, false) == STORAGE_NVS);
    assert(storage_choose(true, false, false) == STORAGE_FILESYSTEM);
    assert(storage_choose(true, true, true) == STORAGE_EFUSE);
    assert(sd_interface_choose(true, true) == STORAGE_SPI_SLAVE);
    assert(sd_interface_choose(false, true) == STORAGE_SD_HOST);
    puts("storage choice tests OK");
    return 0;
}
