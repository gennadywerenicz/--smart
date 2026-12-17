#pragma once
#include <stddef.h>
#include "esp_err.h"

esp_err_t eye_spi_init(int cs_gpio, int mosi_gpio, int sclk_gpio, int miso_gpio);
/* Принять до capacity байт через внутренний DMA-буфер и скопировать в PSRAM.
 * out_len получает фактическое число байт из trans_len. */
esp_err_t eye_spi_receive_to_psram(size_t capacity, size_t *out_len);
