#pragma once
/* Check every pin against your ESP32-S3 board schematic first. */
#define PIN_LED        2
#define PIN_BUTTON     4   /* to GND, internal pull-up, active low */
#define ADC_UNIT       ADC_UNIT_1
#define ADC_CHANNEL    ADC_CHANNEL_0  /* GPIO1 on ESP32-S3 */
#define ADC_ATTEN      ADC_ATTEN_DB_12
#define MEASURE_PERIOD_MS 50
#define CONTROL_PERIOD_MS 10
