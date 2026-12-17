#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "perimetr_protocol.h"

/*
 * Приём фото кусками по ESP-NOW с дозапросом потерянных.
 *
 * Радио теряет пакеты. Это не авария, это норма. Поэтому:
 *  - Глаз шлёт куски окнами и ждёт;
 *  - Мозг ведёт битовую карту принятых кусков;
 *  - по PHOTO_END Мозг отвечает NACK со списком потерянных;
 *  - Глаз досылает только их, до трёх раундов;
 *  - в конце CRC32 всего файла проверяет, что JPEG не битый.
 * Без этого, как в исходном примере, каждое десятое фото приходило бы
 * с дырками и не открывалось.
 */

typedef enum {
    PHOTO_RX_IDLE,
    PHOTO_RX_RECEIVING,
    PHOTO_RX_COMPLETE,
    PHOTO_RX_FAILED,
} photo_rx_state_t;

esp_err_t photo_rx_begin(uint8_t eye_id, const perimetr_photo_begin_t *begin);
void photo_rx_chunk(const perimetr_photo_chunk_t *chunk, uint16_t payload_len);

/* После PHOTO_END: заполнить NACK. Возвращает число потерянных кусков.
 * 0 потерянных + верный CRC32 = фото готово, смотри photo_rx_data(). */
int photo_rx_finish(perimetr_photo_nack_t *nack_out);

photo_rx_state_t photo_rx_state(void);
const uint8_t *photo_rx_data(size_t *len);
uint8_t photo_rx_eye_id(void);
void photo_rx_reset(void);
