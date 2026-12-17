#pragma once
#include "esp_err.h"

/* Инициализировать ADC1 по номеру GPIO, например GPIO1 на ESP32-S3. */
esp_err_t eye_adc_init(int gpio_num);
/* Прочитать сырой отсчёт; милливольты требуют калибровки и делителя. */
esp_err_t eye_adc_read_raw(int *out_raw);
