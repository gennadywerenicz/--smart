#pragma once

/*
 * Мозг: ESP32-S3 N16R8.
 * Панель на двух PCF8574 по I2C: экономим пины и упрощаем проводку.
 * Сирена - отдельный GPIO через MOSFET, не через PCF8574:
 * сирена должна управляться даже если I2C-шина зависла.
 */
#define BRAIN_I2C_SDA_GPIO   GPIO_NUM_8
#define BRAIN_I2C_SCL_GPIO   GPIO_NUM_9
#define BRAIN_SIREN_GPIO     GPIO_NUM_10
#define BRAIN_STATUS_LED_GPIO GPIO_NUM_21

#define BRAIN_PCF_BUTTONS_ADDR 0x20
#define BRAIN_PCF_LEDS_ADDR    0x21

/* Биты PCF8574 кнопок/тумблеров. 0 = активно (контакт на GND). */
#define PANEL_BIT_GUARD      0  /* тумблер ОХРАНА */
#define PANEL_BIT_SIREN      1  /* тумблер СИРЕНА разрешена */
#define PANEL_BIT_LIGHT      2  /* тумблер СВЕТ */
#define PANEL_BIT_PUMP       3  /* тумблер НАСОС */
#define PANEL_BIT_GATES_BTN  4  /* кнопка ВОРОТА */
#define PANEL_BIT_HEATER_BTN 5  /* кнопка ТЭН */
#define PANEL_BIT_PHOTO_BTN  6  /* кнопка ФОТО (запрос у Глаз - в разработке протокола) */
#define PANEL_BIT_BIND_BTN   7  /* кнопка ПРИВЯЗКА, держать 3 секунды */

/* Биты PCF8574 светодиодов. PCF8574 топит ток: 0 = светодиод горит. */
#define LED_BIT_WIFI   0
#define LED_BIT_GUARD  1
#define LED_BIT_SIREN  2
#define LED_BIT_EYE1   3
#define LED_BIT_EYE2   4
#define LED_BIT_EYE3   5
#define LED_BIT_NODES  6
#define LED_BIT_ALARM  7

#define BRAIN_PAIRING_WINDOW_MS 60000
#define BRAIN_SIREN_TRIGGER_MS  10000
#define BRAIN_SIREN_TAMPER_MS   30000
#define BRAIN_EYE_LOST_S        (18 * 3600)
#define BRAIN_NODE_LOST_S       300
