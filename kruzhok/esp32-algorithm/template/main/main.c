/* Kruzhok ESP32-S3 template: GPIO, LEDC, ADC oneshot, tasks, queue.
 * Neutral low-voltage example only. No power stage, no radio.
 * Build: idf.py set-target esp32s3 && idf.py build
 * Hardware test: none yet. Check pins against your board first. */
#include <stdatomic.h>
#include <stdbool.h>
#include "board_config.h"
#include "driver/gpio.h"
#include "driver/ledc.h"
#include "esp_adc/adc_cali.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

static const char *TAG = "template";
static QueueHandle_t s_measure_queue;
static atomic_bool s_run;

typedef struct { int raw; int millivolts; } measurement_t;

static void gpio_init_safe(void)
{
    gpio_config_t out = {
        .pin_bit_mask = (1ULL << PIN_LED) | (1ULL << PIN_PWM),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&out));
    ESP_ERROR_CHECK(gpio_set_level(PIN_LED, 0));
    ESP_ERROR_CHECK(gpio_set_level(PIN_PWM, 0));

    gpio_config_t in = {
        .pin_bit_mask = (1ULL << PIN_BUTTON),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&in));
}

static void ledc_init_safe(void)
{
    ledc_timer_config_t timer = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .duty_resolution = LEDC_TIMER_10_BIT,
        .timer_num = LEDC_TIMER_0,
        .freq_hz = PWM_FREQ_HZ,
        .clk_cfg = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));
    ledc_channel_config_t channel = {
        .gpio_num = PIN_PWM,
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel = LEDC_CHANNEL_0,
        .intr_type = LEDC_INTR_DISABLE,
        .timer_sel = LEDC_TIMER_0,
        .duty = 0,
        .hpoint = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&channel));
}

static void pwm_set_percent(int percent)
{
    if (percent < 0) percent = 0;
    if (percent > 100) percent = 100;
    uint32_t duty = (uint32_t)((1 << PWM_RES_BITS) - 1) * (uint32_t)percent / 100;
    ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0, duty));
    ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0));
}

static void measure_task(void *arg)
{
    adc_oneshot_unit_handle_t adc = NULL;
    adc_oneshot_unit_init_cfg_t unit_cfg = { .unit_id = ADC_UNIT };
    ESP_ERROR_CHECK(adc_oneshot_new_unit(&unit_cfg, &adc));
    adc_oneshot_chan_cfg_t chan_cfg = {
        .atten = ADC_ATTEN,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    ESP_ERROR_CHECK(adc_oneshot_config_channel(adc, ADC_CHANNEL, &chan_cfg));

    adc_cali_handle_t cali = NULL;
    adc_cali_curve_fitting_config_t cali_cfg = {
        .unit_id = ADC_UNIT,
        .chan = ADC_CHANNEL,
        .atten = ADC_ATTEN,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    bool calibrated = adc_cali_create_scheme_curve_fitting(&cali_cfg, &cali) == ESP_OK;
    if (!calibrated) ESP_LOGW(TAG, "ADC calibration unavailable, raw only");

    TickType_t last = xTaskGetTickCount();
    while (true) {
        measurement_t m = {0};
        if (adc_oneshot_read(adc, ADC_CHANNEL, &m.raw) == ESP_OK) {
            if (calibrated) adc_cali_raw_to_voltage(cali, m.raw, &m.millivolts);
            xQueueOverwrite(s_measure_queue, &m);
        }
        vTaskDelayUntil(&last, pdMS_TO_TICKS(MEASURE_PERIOD_MS));
    }
}

static void control_task(void *arg)
{
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    TickType_t last = xTaskGetTickCount();
    while (true) {
        bool pressed = gpio_get_level(PIN_BUTTON) == 0;
        atomic_store(&s_run, pressed);
        pwm_set_percent(pressed ? 50 : 0);
        gpio_set_level(PIN_LED, pressed ? 1 : 0);
        ESP_ERROR_CHECK(esp_task_wdt_reset());
        vTaskDelayUntil(&last, pdMS_TO_TICKS(CONTROL_PERIOD_MS));
    }
}

static void log_task(void *arg)
{
    while (true) {
        measurement_t m;
        if (xQueueReceive(s_measure_queue, &m, pdMS_TO_TICKS(1000)) == pdTRUE) {
            ESP_LOGI(TAG, "run=%d adc_raw=%d adc_mv=%d stack_hwm=%u",
                     atomic_load(&s_run) ? 1 : 0, m.raw, m.millivolts,
                     (unsigned)uxTaskGetStackHighWaterMark(NULL));
        }
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "HELLO reset_reason=%d", (int)esp_reset_reason());
    gpio_init_safe();
    ledc_init_safe();
    pwm_set_percent(0);
    s_measure_queue = xQueueCreate(1, sizeof(measurement_t));
    configASSERT(s_measure_queue != NULL);
    xTaskCreate(measure_task, "measure", 4096, NULL, 5, NULL);
    xTaskCreate(control_task, "control", 4096, NULL, 10, NULL);
    xTaskCreate(log_task, "log", 4096, NULL, 2, NULL);
}
