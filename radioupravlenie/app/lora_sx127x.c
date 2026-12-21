/* SX1276/78: регистры по даташиту Semtech. */
#include "lora_sx127x.h"
#include <string.h>
#include "driver/gpio.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "lora";

enum {
    REG_FIFO = 0x00, REG_OP_MODE = 0x01, REG_FRF_MSB = 0x06,
    REG_PA_CONFIG = 0x09, REG_LNA = 0x0C, REG_FIFO_ADDR_PTR = 0x0D,
    REG_FIFO_TX_BASE = 0x0E, REG_FIFO_RX_BASE = 0x0F,
    REG_FIFO_RX_CURRENT = 0x10, REG_IRQ_FLAGS = 0x12,
    REG_RX_NB_BYTES = 0x13, REG_PKT_SNR = 0x19, REG_PKT_RSSI = 0x1A,
    REG_MODEM_CONFIG1 = 0x1D, REG_MODEM_CONFIG2 = 0x1E,
    REG_PREAMBLE_MSB = 0x20, REG_PAYLOAD_LEN = 0x22,
    REG_MODEM_CONFIG3 = 0x26, REG_DETECT_OPT = 0x31,
    REG_DETECTION_THRESH = 0x37, REG_SYNC_WORD = 0x39,
    REG_DIO_MAPPING1 = 0x40, REG_VERSION = 0x42, REG_PA_DAC = 0x4D,
};
#define MODE_SLEEP   0x80
#define MODE_STDBY   0x81
#define MODE_TX      0x83
#define MODE_RX_CONT 0x85
#define IRQ_TX_DONE  0x08
#define IRQ_RX_DONE  0x40
#define IRQ_PAYLOAD_CRC_ERR 0x20

static uint8_t reg_read(lora_dev_t *d, uint8_t addr)
{
    uint8_t tx[2] = { (uint8_t)(addr & 0x7F), 0 }, rx[2] = {0};
    spi_transaction_t t = { .length = 16, .tx_buffer = tx, .rx_buffer = rx };
    spi_device_transmit(d->spi, &t);
    return rx[1];
}
static void reg_write(lora_dev_t *d, uint8_t addr, uint8_t val)
{
    uint8_t tx[2] = { (uint8_t)(addr | 0x80), val };
    spi_transaction_t t = { .length = 16, .tx_buffer = tx };
    spi_device_transmit(d->spi, &t);
}

bool lora_init(lora_dev_t *d, spi_host_device_t host, int cs, int rst, int dio0,
               uint32_t freq_hz, uint32_t bw_hz, uint8_t sf, uint8_t cr, int8_t tx_dbm)
{
    memset(d, 0, sizeof(*d));
    d->cs = cs; d->rst = rst; d->dio0 = dio0;
    spi_device_interface_config_t cfg = {
        .clock_speed_hz = 4000000, .mode = 0,
        .spics_io_num = cs, .queue_size = 1,
    };
    if (spi_bus_add_device(host, &cfg, &d->spi) != ESP_OK) return false;
    if (rst >= 0) {
        gpio_set_direction(rst, GPIO_MODE_OUTPUT);
        gpio_set_level(rst, 0); vTaskDelay(pdMS_TO_TICKS(10));
        gpio_set_level(rst, 1); vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (dio0 >= 0) gpio_set_direction(dio0, GPIO_MODE_INPUT);
    uint8_t ver = reg_read(d, REG_VERSION);
    d->present = (ver == 0x12);
    if (!d->present) {
        ESP_LOGW(TAG, "CS=%d: версия 0x%02x, модуля нет или проводка не та", cs, ver);
        return false;
    }
    reg_write(d, REG_OP_MODE, MODE_SLEEP);
    uint64_t frf = ((uint64_t)freq_hz << 19) / 32000000u;
    reg_write(d, REG_FRF_MSB, (frf >> 16) & 0xFF);
    reg_write(d, REG_FRF_MSB + 1, (frf >> 8) & 0xFF);
    reg_write(d, REG_FRF_MSB + 2, frf & 0xFF);
    reg_write(d, REG_FIFO_TX_BASE, 0);
    reg_write(d, REG_FIFO_RX_BASE, 0);
    reg_write(d, REG_LNA, 0x23);                    /* LNA max gain + boost HF */
    reg_write(d, REG_MODEM_CONFIG3, 0x04);          /* AGC on */
    /* BW: 125к=7, 250к=8, 500к=9; CR 1..4; explicit header */
    uint8_t bw_code = bw_hz >= 500000 ? 9 : bw_hz >= 250000 ? 8 : 7;
    reg_write(d, REG_MODEM_CONFIG1, (bw_code << 4) | ((cr & 0x07) << 1));
    reg_write(d, REG_MODEM_CONFIG2, (sf << 4) | 0x04);  /* SF + CRC on */
    if (sf == 6) {  /* SF6 требует особых detect-регистров */
        reg_write(d, REG_DETECT_OPT, 0xC5);
        reg_write(d, REG_DETECTION_THRESH, 0x0C);
    } else {
        reg_write(d, REG_DETECT_OPT, 0xC3);
        reg_write(d, REG_DETECTION_THRESH, 0x0A);
    }
    reg_write(d, REG_PREAMBLE_MSB, 0);
    reg_write(d, REG_PREAMBLE_MSB + 1, 8);
    reg_write(d, REG_SYNC_WORD, 0x12);              /* приватная сеть, не LoRaWAN */
    /* PA_BOOST: Pout = 2 + OutputPower (до 17 дБм без PA_DAC boost) */
    if (tx_dbm > 17) tx_dbm = 17;
    if (tx_dbm < 2) tx_dbm = 2;
    reg_write(d, REG_PA_DAC, 0x84);
    reg_write(d, REG_PA_CONFIG, 0x80 | (uint8_t)(tx_dbm - 2));
    reg_write(d, REG_DIO_MAPPING1, 0x00);           /* DIO0 = RxDone */
    reg_write(d, REG_OP_MODE, MODE_RX_CONT);
    ESP_LOGI(TAG, "CS=%d OK: %lu Гц SF%u BW%lu %d дБм",
             cs, (unsigned long)freq_hz, sf, (unsigned long)bw_hz, tx_dbm);
    return true;
}

bool lora_send(lora_dev_t *d, const uint8_t *buf, uint8_t len, uint32_t timeout_ms)
{
    if (!d->present || len == 0) return false;
    reg_write(d, REG_OP_MODE, MODE_STDBY);
    reg_write(d, REG_FIFO_ADDR_PTR, 0);
    for (uint8_t i = 0; i < len; i++) reg_write(d, REG_FIFO, buf[i]);
    reg_write(d, REG_PAYLOAD_LEN, len);
    reg_write(d, REG_IRQ_FLAGS, 0xFF);
    reg_write(d, REG_OP_MODE, MODE_TX);
    uint32_t waited = 0;
    while (!(reg_read(d, REG_IRQ_FLAGS) & IRQ_TX_DONE)) {
        if (waited >= timeout_ms) {
            reg_write(d, REG_OP_MODE, MODE_RX_CONT);
            return false;
        }
        vTaskDelay(pdMS_TO_TICKS(2));
        waited += 2;
    }
    reg_write(d, REG_IRQ_FLAGS, IRQ_TX_DONE);
    reg_write(d, REG_OP_MODE, MODE_RX_CONT);
    return true;
}

uint8_t lora_poll_rx(lora_dev_t *d, uint8_t *buf, uint8_t cap)
{
    if (!d->present) return 0;
    uint8_t irq = reg_read(d, REG_IRQ_FLAGS);
    if (!(irq & IRQ_RX_DONE)) return 0;
    reg_write(d, REG_IRQ_FLAGS, 0xFF);
    if (irq & IRQ_PAYLOAD_CRC_ERR) return 0;
    uint8_t len = reg_read(d, REG_RX_NB_BYTES);
    if (len == 0 || len > cap) return 0;
    reg_write(d, REG_FIFO_ADDR_PTR, reg_read(d, REG_FIFO_RX_CURRENT));
    for (uint8_t i = 0; i < len; i++) buf[i] = reg_read(d, REG_FIFO);
    d->last_snr_q = (int8_t)reg_read(d, REG_PKT_SNR);
    /* RSSI: для HF-порта (868) смещение -157 дБм по даташиту */
    d->last_rssi = (int8_t)((int)reg_read(d, REG_PKT_RSSI) - 157);
    return len;
}
