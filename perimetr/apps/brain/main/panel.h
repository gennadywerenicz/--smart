#pragma once

#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

/* Панель Мозга на двух PCF8574:
 *  - 0x20: тумблеры и кнопки, контакт на GND, 0 = активно;
 *  - 0x21: светодиоды, PCF8574 топит ток, 0 = горит.
 * Тумблер - это состояние, его видно глазами. Кнопка - это действие,
 * поэтому в main.c кнопки обрабатываются по фронту, а не по уровню. */

esp_err_t panel_init(void);

/* Прочитать байт тумблеров/кнопок. false при ошибке I2C. */
bool panel_read(uint8_t *value);

/* Зажечь светодиоды по маске LED_BIT_*: бит=1 в маске = горит. */
esp_err_t panel_set_leds(uint8_t led_mask);

/* Сирена отдельным GPIO через MOSFET. */
esp_err_t panel_siren_init(void);
void panel_siren_set(bool on);
