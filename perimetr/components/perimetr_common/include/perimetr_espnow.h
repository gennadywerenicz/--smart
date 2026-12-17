#pragma once

/*
 * Транспорт ESP-NOW для всех трёх блоков.
 *
 * Главные правила, нарушенные в исходном примере и исправленные здесь:
 *  1. Перед отправкой на конкретный MAC peer ОБЯЗАТЕЛЬНО добавляется
 *     через esp_now_add_peer(), иначе esp_now_send() возвращает ошибку.
 *  2. Callback приёма ничего тяжёлого не делает: только кладёт пакет
 *     в очередь. Сирена, Telegram и фото обрабатываются в обычной задаче.
 *  3. Длина и CRC пакета проверяются до того, как к нему прикоснулись.
 */

#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "perimetr_protocol.h"

typedef struct {
    uint8_t mac[6];
    uint8_t len;
    uint8_t data[PERIMETR_MAX_PACKET];
} perimetr_rx_item_t;

/* Инициализация ESP-NOW. Wi-Fi к этому моменту уже должен быть поднят
 * (STA или AP), а channel должен совпадать с каналом Wi-Fi.
 * recv_queue создаёт вызывающий код: элементы perimetr_rx_item_t. */
esp_err_t perimetr_espnow_init(uint8_t channel, QueueHandle_t recv_queue);

/* Добавить peer, если его ещё нет. encrypt=true включает шифрование
 * ESP-NOW ключом из Kconfig (CONFIG_PERIMETR_ESPNOW_LMK). */
esp_err_t perimetr_espnow_add_peer(const uint8_t mac[6], uint8_t channel,
                                   bool encrypt);

/* Отправить готовый пакет. Для broadcast mac = FF:FF:FF:FF:FF:FF. */
esp_err_t perimetr_espnow_send_raw(const uint8_t mac[6],
                                   const perimetr_packet_t *pkt, size_t len);

/* Собрать и отправить пакет одним вызовом. seq ведёт вызывающий код. */
esp_err_t perimetr_espnow_send(const uint8_t mac[6], uint8_t type,
                               uint8_t src_id, uint8_t dst_id, uint16_t seq,
                               const void *payload, uint16_t payload_len);
