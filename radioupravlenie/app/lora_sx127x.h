/* Минимальный драйвер SX1276/SX1278 (модули Ra-01/Ra-02 и подобные).
 * Только то, что надо мосту: init, TX пакета, RX пакета опросом DIO0
 * или регистра IRQ. Без прерываний: мост крутит опрос в своей задаче —
 * проще и предсказуемее при нескольких модулях на одной SPI-шине. */
#pragma once
#include <stdint.h>
#include <stdbool.h>
#include "driver/spi_master.h"

typedef struct {
    spi_device_handle_t spi;
    int cs, rst, dio0;
    bool present;        /* версия чипа прочиталась (0x12) */
    int8_t last_rssi;    /* дБм последнего принятого пакета */
    int8_t last_snr_q;   /* SNR*4 последнего пакета */
} lora_dev_t;

/* Общая SPI-шина инициализируется один раз вызывающим кодом. */
bool lora_init(lora_dev_t *d, spi_host_device_t host, int cs, int rst, int dio0,
               uint32_t freq_hz, uint32_t bw_hz, uint8_t sf, uint8_t cr, int8_t tx_dbm);
/* Передать пакет и дождаться TxDone (блокирующе, до timeout_ms). */
bool lora_send(lora_dev_t *d, const uint8_t *buf, uint8_t len, uint32_t timeout_ms);
/* Неблокирующе: если пакет принят — скопировать и вернуть длину, иначе 0. */
uint8_t lora_poll_rx(lora_dev_t *d, uint8_t *buf, uint8_t cap);
