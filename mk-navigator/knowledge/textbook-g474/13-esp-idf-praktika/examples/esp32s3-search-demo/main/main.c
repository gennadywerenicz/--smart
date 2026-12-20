#include <stdint.h>
#include "esp_err.h"
#include "esp_log.h"
#include "eye_adc.h"
#include "eye_espnow.h"
#include "eye_spi.h"

static const char *TAG = "search_demo";

void app_main(void)
{
    /* Пины образца: ADC GPIO1; SPI CS/MOSI/SCLK/MISO = 10/11/12/13. */
    ESP_ERROR_CHECK(eye_adc_init(1));
    int raw = 0;
    ESP_ERROR_CHECK(eye_adc_read_raw(&raw));
    ESP_LOGI(TAG, "ADC raw=%d", raw);

    ESP_ERROR_CHECK(eye_spi_init(10, 11, 12, 13));

    /* Placeholder MAC: в рабочем проекте адрес берётся из привязки/NVS. */
    const uint8_t brain_mac[6] = {0x02, 0x00, 0x00, 0x00, 0x00, 0x01};
    ESP_ERROR_CHECK(eye_espnow_init(1, brain_mac));
    ESP_ERROR_CHECK(eye_espnow_send_motion());
}
