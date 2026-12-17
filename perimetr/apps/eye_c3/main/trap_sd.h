#pragma once

#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

/*
 * Забрать SD-карту у фотоловушки и вернуть обратно.
 *
 * Последовательность: питание ловушки выкл -> пауза -> питание SD
 * от Глаза и подключение SPI-линий аналоговым ключом -> монтаж FAT.
 * Возврат в обратном порядке. При любой ошибке питание ловушке
 * возвращается: дом не должен остаться без Глаза из-за нашего сбоя.
 *
 * Честно: переживёт ли конкретная дешёвая ловушка такой дележ карты,
 * проверяется только на ней самой, 100 циклами подряд.
 */

#define TRAP_SD_MAX_FILES 64

typedef struct {
    char path[160];
    char name[48];
    uint32_t size;
    uint8_t kind;  /* 0 = фото, 1 = видео, 2 = прочее */
} trap_file_t;

esp_err_t trap_sd_take_over(void);
void trap_sd_give_back(void);

/* Список файлов карты, отсортированный от старых к новым. */
int trap_sd_list_files(trap_file_t *files, int max_files);
