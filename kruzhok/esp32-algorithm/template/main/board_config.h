#pragma once
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"

/* ESP32-S3 example pins. Check against your board schematic first:
 * strapping GPIO0/3/45/46, USB GPIO19/20, flash/PSRAM GPIO26-37,
 * UART0 GPIO43/44 are not used here. */
#define PIN_LED        GPIO_NUM_2
#define PIN_BUTTON     GPIO_NUM_4   /* button to GND, pressed = 0 */
#define PIN_PWM        GPIO_NUM_5
#define ADC_UNIT       ADC_UNIT_1
#define ADC_CHANNEL    ADC_CHANNEL_0 /* GPIO1 on ESP32-S3 */
#define ADC_ATTEN      ADC_ATTEN_DB_12

#define PWM_FREQ_HZ    20000
#define PWM_RES_BITS   10
#define MEASURE_PERIOD_MS 100
#define CONTROL_PERIOD_MS 10
