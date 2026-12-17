#pragma once

#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

/*
 * Фото напрямую в PSRAM.
 *
 * Камера OV2640/OV5640 отдаёт готовый JPEG, драйвер кладёт его
 * в frame buffer в PSRAM (CAMERA_FB_IN_PSRAM). Оттуда куски уходят
 * Мозгу по ESP-NOW. SD-карты, файловой системы и чужой фотоловушки
 * в этой цепочке нет вообще.
 *
 * Цена решения честно: своя камера означает свой объектив, свою
 * ИК-подсветку для ночи и свой корпус. Чужая фотоловушка всё это
 * давала готовым, но её SD нельзя было надёжно делить.
 */

/* Сделать снимок. out_buf указывает в PSRAM frame buffer,
 * освобождать только через camera_photo_release(). */
esp_err_t camera_photo_capture(const uint8_t **out_buf, size_t *out_len);
void camera_photo_release(void);
