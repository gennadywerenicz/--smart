/* Kruzhok FreeRTOS example for ESP32-S3, ESP-IDF 5.x.
 * measure -> mailbox (queue size 1, xQueueOverwrite) -> log
 * button ISR -> task notification -> control
 * control is subscribed to the task watchdog and resets it
 * only after a successful iteration.
 * Neutral low-voltage example. No power stage, no radio.
 * Build: idf.py set-target esp32s3 && idf.py build
 * Hardware test: none yet. Check pins against your board. */
#include <stdbool.h>
#include "board_config.h"
#include "driver/gpio.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_log.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"

static const char *TAG = "freertos";
static QueueHandle_t s_measure_mailbox;
static TaskHandle_t s_control_handle;

typedef struct { int raw; uint32_t tick; } measurement_t;

static void IRAM_ATTR button_isr(void *arg)
{
    BaseType_t woken = pdFALSE;
    vTaskNotifyGiveFromISR(s_control_handle, &woken);
    portYIELD_FROM_ISR(woken);
}

static void gpio_init_safe(void)
{
    gpio_config_t out = {
        .pin_bit_mask = (1ULL << PIN_LED),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&out));
    ESP_ERROR_CHECK(gpio_set_level(PIN_LED, 0));

    gpio_config_t in = {
        .pin_bit_mask = (1ULL << PIN_BUTTON),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_NEGEDGE,
    };
    ESP_ERROR_CHECK(gpio_config(&in));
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

    TickType_t last_wake = xTaskGetTickCount();
    for (;;) {
        measurement_t m = { .raw = 0, .tick = (uint32_t)xTaskGetTickCount() };
        if (adc_oneshot_read(adc, ADC_CHANNEL, &m.raw) == ESP_OK) {
            /* Mailbox: only the freshest value matters.
             * Plain xQueueSend would fail on a full queue,
             * it does not drop the old value. */
            xQueueOverwrite(s_measure_mailbox, &m);
        }
        vTaskDelayUntil(&last_wake, pdMS_TO_TICKS(MEASURE_PERIOD_MS));
    }
}

static void control_task(void *arg)
{
    /* Subscribe this task to the task watchdog. vTaskDelay()
     * alone does not feed it; esp_task_wdt_reset() does,
     * after the iteration actually succeeded. */
    ESP_ERROR_CHECK(esp_task_wdt_add(NULL));
    bool led = false;
    for (;;) {
        /* Sleep until the button ISR notifies us, but wake at
         * least every CONTROL_PERIOD_MS to prove progress. */
        uint32_t events = ulTaskNotifyTake(pdTRUE,
                                           pdMS_TO_TICKS(CONTROL_PERIOD_MS));
        if (events > 0) {
            led = !led;
            gpio_set_level(PIN_LED, led ? 1 : 0);
            ESP_LOGI(TAG, "button event, led=%d", led ? 1 : 0);
        }
        ESP_ERROR_CHECK(esp_task_wdt_reset());
    }
}

static void log_task(void *arg)
{
    for (;;) {
        measurement_t m;
        if (xQueueReceive(s_measure_mailbox, &m, pdMS_TO_TICKS(1000)) == pdTRUE) {
            ESP_LOGI(TAG, "adc_raw=%d tick=%lu stack_hwm_bytes=%u",
                     m.raw, (unsigned long)m.tick,
                     (unsigned)uxTaskGetStackHighWaterMark(NULL));
        }
        vTaskDelay(pdMS_TO_TICKS(500));
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "HELLO reset_reason=%d", (int)esp_reset_reason());
    gpio_init_safe();

    s_measure_mailbox = xQueueCreate(1, sizeof(measurement_t));
    configASSERT(s_measure_mailbox != NULL);

    /* Priorities: log 2, measure 4, control 5.
     * System tasks (Wi-Fi, timer, idle) must not starve,
     * so учебные задачи не получают приоритеты 10-11. */
    configASSERT(xTaskCreate(log_task, "log", 4096, NULL, 2, NULL) == pdPASS);
    configASSERT(xTaskCreate(measure_task, "measure", 4096, NULL, 4, NULL) == pdPASS);
    configASSERT(xTaskCreate(control_task, "control", 4096, NULL, 5,
                             &s_control_handle) == pdPASS);

    ESP_ERROR_CHECK(gpio_install_isr_service(0));
    ESP_ERROR_CHECK(gpio_isr_handler_add(PIN_BUTTON, button_isr, NULL));
}
