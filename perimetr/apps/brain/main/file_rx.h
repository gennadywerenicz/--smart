#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"
#include "perimetr_protocol.h"

/*
 * Приём файла с SD фотоловушки от Глаза на C3.
 *
 * Видео в PSRAM целиком не кладём: куски пишутся потоково в FAT
 * по своему смещению, битовая карта помнит принятые, потерянные
 * дозапрашиваются NACK-ом. В конце CRC32 файла сверяется чтением.
 */

esp_err_t file_rx_begin(uint8_t eye_id, const perimetr_file_begin_t *begin);
void file_rx_chunk(const perimetr_file_chunk_t *chunk, uint16_t payload_len);

/* После FILE_END: заполнить NACK. 0 = файл принят целиком и CRC верный,
 * >0 = столько кусков потеряно, <0 = ошибка. */
int file_rx_finish(perimetr_file_nack_t *nack_out);

bool file_rx_is_photo(void);
const char *file_rx_path(void);
uint8_t file_rx_eye_id(void);
void file_rx_reset(void);
