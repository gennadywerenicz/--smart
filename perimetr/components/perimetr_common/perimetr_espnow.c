#include "perimetr_espnow.h"

#include <string.h>

#include "esp_log.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "sdkconfig.h"

static const char *TAG = "perimetr_espnow";
static QueueHandle_t s_rx_queue;

static void on_recv(const esp_now_recv_info_t *info,
                    const uint8_t *data, int len)
{
    if (info == NULL || data == NULL || s_rx_queue == NULL) {
        return;
    }
    if (!perimetr_packet_valid(data, (size_t)len)) {
        return;  /* чужой или битый пакет: молча выбрасываем */
    }
    perimetr_rx_item_t item;
    memcpy(item.mac, info->src_addr, 6);
    item.len = (uint8_t)len;
    memcpy(item.data, data, len);
    /* Очередь полна - пакет теряется, но callback не блокируется.
     * Для фото это нормально: потерянные куски запросит NACK. */
    xQueueSend(s_rx_queue, &item, 0);
}

esp_err_t perimetr_espnow_init(uint8_t channel, QueueHandle_t recv_queue)
{
    s_rx_queue = recv_queue;

    esp_err_t err = esp_now_init();
    if (err != ESP_OK) {
        return err;
    }

#ifdef CONFIG_PERIMETR_ESPNOW_PMK
    /* PMK - общий ключ, из которого выводятся ключи шифрования peer-ов.
     * Значение по умолчанию в Kconfig - учебное, для боевого дома смени его
     * одинаково на всех блоках. */
    err = esp_now_set_pmk((const uint8_t *)CONFIG_PERIMETR_ESPNOW_PMK);
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "PMK не установился: %s", esp_err_to_name(err));
    }
#endif

    err = esp_now_register_recv_cb(on_recv);
    if (err != ESP_OK) {
        return err;
    }

    /* Broadcast-peer нужен для DISCOVERY при привязке. */
    static const uint8_t broadcast[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    return perimetr_espnow_add_peer(broadcast, channel, false);
}

esp_err_t perimetr_espnow_add_peer(const uint8_t mac[6], uint8_t channel,
                                   bool encrypt)
{
    if (esp_now_is_peer_exist(mac)) {
        return ESP_OK;
    }
    esp_now_peer_info_t peer = {
        .channel = channel,
        .ifidx = WIFI_IF_STA,
        .encrypt = encrypt,
    };
    memcpy(peer.peer_addr, mac, 6);
#ifdef CONFIG_PERIMETR_ESPNOW_LMK
    if (encrypt) {
        memcpy(peer.lmk, CONFIG_PERIMETR_ESPNOW_LMK, ESP_NOW_KEY_LEN);
    }
#endif
    return esp_now_add_peer(&peer);
}

esp_err_t perimetr_espnow_send_raw(const uint8_t mac[6],
                                   const perimetr_packet_t *pkt, size_t len)
{
    return esp_now_send(mac, (const uint8_t *)pkt, len);
}

esp_err_t perimetr_espnow_send(const uint8_t mac[6], uint8_t type,
                               uint8_t src_id, uint8_t dst_id, uint16_t seq,
                               const void *payload, uint16_t payload_len)
{
    perimetr_packet_t pkt;
    size_t len = perimetr_packet_build(&pkt, type, src_id, dst_id, seq,
                                       payload, payload_len);
    if (len == 0) {
        return ESP_ERR_INVALID_ARG;
    }
    return perimetr_espnow_send_raw(mac, &pkt, len);
}
