#include "eye_spi.h"
#include <string.h>
#include "driver/gpio.h"
#include "driver/spi_slave.h"
#include "esp_check.h"
#include "esp_heap_caps.h"
#include "freertos/FreeRTOS.h"

#define EYE_SPI_DMA_BYTES 4096
static uint8_t *s_dma_buf;
static uint8_t *s_psram_buf;

esp_err_t eye_spi_init(int cs_gpio, int mosi_gpio, int sclk_gpio, int miso_gpio)
{
    spi_bus_config_t bus = {.mosi_io_num = mosi_gpio, .miso_io_num = miso_gpio,
        .sclk_io_num = sclk_gpio, .quadwp_io_num = -1, .quadhd_io_num = -1,
        .max_transfer_sz = EYE_SPI_DMA_BYTES};
    spi_slave_interface_config_t slave = {.mode = 0, .spics_io_num = cs_gpio,
        .queue_size = 3, .flags = 0};
    gpio_set_pull_mode(mosi_gpio, GPIO_PULLUP_ONLY);
    gpio_set_pull_mode(sclk_gpio, GPIO_PULLUP_ONLY);
    gpio_set_pull_mode(cs_gpio, GPIO_PULLUP_ONLY);
    ESP_RETURN_ON_ERROR(spi_slave_initialize(SPI2_HOST, &bus, &slave, SPI_DMA_CH_AUTO), "eye_spi", "init");
    s_dma_buf = heap_caps_aligned_alloc(64, EYE_SPI_DMA_BYTES, MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL);
    if (!s_dma_buf) return ESP_ERR_NO_MEM;
    s_psram_buf = heap_caps_malloc(EYE_SPI_DMA_BYTES, MALLOC_CAP_SPIRAM);
    return s_psram_buf ? ESP_OK : ESP_ERR_NO_MEM;
}

esp_err_t eye_spi_receive_to_psram(size_t capacity, size_t *out_len)
{
    if (!s_dma_buf || !s_psram_buf || !out_len || capacity == 0 || capacity > EYE_SPI_DMA_BYTES) return ESP_ERR_INVALID_ARG;
    spi_slave_transaction_t trans = {.length = capacity * 8, .rx_buffer = s_dma_buf, .tx_buffer = NULL};
    ESP_RETURN_ON_ERROR(spi_slave_transmit(SPI2_HOST, &trans, portMAX_DELAY), "eye_spi", "transmit");
    *out_len = trans.trans_len / 8;
    memcpy(s_psram_buf, s_dma_buf, *out_len);
    return ESP_OK;
}
