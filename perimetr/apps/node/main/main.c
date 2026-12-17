/*
 * ПЕРИМЕТР: Узел (ESP32-C3).
 *
 * Ворота, насос, ТЭН, свет, датчики. Питание от сети, поэтому не спит:
 * слушает команды Мозга, докладывает входы при изменении и heartbeat
 * раз в минуту.
 *
 * Страховки, которых не было в исходном примере:
 *  - peer Мозга добавляется перед отправкой, иначе ESP-NOW не работает;
 *  - команда подтверждается ACK и применяется только от привязанного Мозга;
 *  - выход с pulse_ms выключается сам, а любой выход - не позже
 *    CONFIG_PERIMETR_NODE_MAX_ON_MS, даже если Мозг завис;
 *  - входы с антидребезгом, а не сырой опрос каждые 100 мс.
 */

#include <string.h>

#include "app_config.h"
#include "driver/gpio.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "perimetr_espnow.h"
#include "sdkconfig.h"

static const char *TAG = "node";

static const gpio_num_t s_in_gpios[NODE_IO_COUNT] = NODE_IN_GPIOS;
static const gpio_num_t s_out_gpios[NODE_IO_COUNT] = NODE_OUT_GPIOS;

static QueueHandle_t s_rx_queue;
static uint8_t s_my_id;
static uint8_t s_brain_mac[6];
static uint8_t s_channel = CONFIG_PERIMETR_CHANNEL;
static uint16_t s_seq;
static uint8_t s_outputs;
static int64_t s_outputs_off_at_us;

static void load_identity(void)
{
    nvs_handle_t handle;
    if (nvs_open("node", NVS_READONLY, &handle) == ESP_OK) {
        nvs_get_u8(handle, "id", &s_my_id);
        nvs_get_u8(handle, "channel", &s_channel);
        size_t len = sizeof(s_brain_mac);
        nvs_get_blob(handle, "brain", s_brain_mac, &len);
        nvs_close(handle);
    }
}

static void save_identity(void)
{
    nvs_handle_t handle;
    if (nvs_open("node", NVS_READWRITE, &handle) == ESP_OK) {
        nvs_set_u8(handle, "id", s_my_id);
        nvs_set_u8(handle, "channel", s_channel);
        nvs_set_blob(handle, "brain", s_brain_mac, sizeof(s_brain_mac));
        nvs_commit(handle);
        nvs_close(handle);
    }
}

static uint8_t read_inputs_raw(void)
{
    uint8_t value = 0;
    for (int i = 0; i < NODE_IO_COUNT; i++) {
        if (gpio_get_level(s_in_gpios[i]) == 0) {  /* сухой контакт на GND */
            value |= (1 << i);
        }
    }
    return value;
}

static void apply_outputs(uint8_t mask, uint32_t pulse_ms)
{
    s_outputs = mask;
    for (int i = 0; i < NODE_IO_COUNT; i++) {
        gpio_set_level(s_out_gpios[i], (mask & (1 << i)) ? 1 : 0);
    }
    if (mask == 0) {
        s_outputs_off_at_us = 0;
        return;
    }
    uint32_t effective_ms = pulse_ms;
    if (effective_ms == 0 ||
        effective_ms > CONFIG_PERIMETR_NODE_MAX_ON_MS) {
        effective_ms = CONFIG_PERIMETR_NODE_MAX_ON_MS;
    }
    s_outputs_off_at_us = esp_timer_get_time() +
                          (int64_t)effective_ms * 1000;
    ESP_LOGI(TAG, "Выходы 0x%02X, автоотключение через %lu мс",
             mask, (unsigned long)effective_ms);
}

static void send_status(uint8_t type, uint8_t inputs)
{
    if (s_my_id == 0) {
        return;
    }
    perimetr_status_t status = {
        .battery_mv = 0,  /* питание от сети */
        .inputs = inputs,
        .outputs = s_outputs,
        .uptime_s = (uint32_t)(esp_timer_get_time() / 1000000),
    };
    perimetr_espnow_send(s_brain_mac, type, s_my_id, PERIMETR_BRAIN_ID,
                         s_seq++, &status, sizeof(status));
}

static bool wait_pair_ack(uint32_t timeout_ms, perimetr_rx_item_t *out)
{
    int64_t deadline = esp_timer_get_time() + (int64_t)timeout_ms * 1000;
    while (esp_timer_get_time() < deadline) {
        if (xQueueReceive(s_rx_queue, out, pdMS_TO_TICKS(100)) == pdTRUE) {
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)out->data;
            if (pkt->type == PERIMETR_MSG_PAIR_ACK) {
                return true;
            }
        }
    }
    return false;
}

static bool pair_with_brain(void)
{
    static const uint8_t broadcast[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    perimetr_discovery_t disc = {
        .device_type = CONFIG_PERIMETR_NODE_TYPE,
        .fw_major = 3,
        .fw_minor = 0,
        .capabilities = 0,
    };
    for (uint8_t channel = 1; channel <= 13; channel++) {
        esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
        perimetr_espnow_send(broadcast, PERIMETR_MSG_DISCOVERY,
                             0, PERIMETR_BROADCAST_ID, s_seq++,
                             &disc, sizeof(disc));
        perimetr_rx_item_t item;
        if (wait_pair_ack(700, &item)) {
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)item.data;
            if (pkt->payload_len < sizeof(perimetr_pair_ack_t)) {
                continue;
            }
            const perimetr_pair_ack_t *ack =
                (const perimetr_pair_ack_t *)pkt->payload;
            s_my_id = ack->assigned_id;
            s_channel = ack->channel;
            memcpy(s_brain_mac, item.mac, 6);
            save_identity();
            esp_wifi_set_channel(s_channel, WIFI_SECOND_CHAN_NONE);
            perimetr_espnow_add_peer(s_brain_mac, s_channel, true);
            ESP_LOGI(TAG, "Привязан к Мозгу: ID %u, канал %u, тип %s",
                     s_my_id, s_channel,
                     perimetr_device_type_name(CONFIG_PERIMETR_NODE_TYPE));
            return true;
        }
    }
    ESP_LOGW(TAG, "Мозг не нашёлся: открыто ли окно привязки кнопкой?");
    return false;
}

static void handle_packet(const perimetr_rx_item_t *item, uint8_t inputs)
{
    const perimetr_packet_t *pkt = (const perimetr_packet_t *)item->data;

    /* Команды принимаем только от привязанного Мозга и только себе. */
    if (memcmp(item->mac, s_brain_mac, 6) != 0) {
        return;
    }
    if (pkt->type == PERIMETR_MSG_COMMAND && pkt->dst_id == s_my_id &&
        pkt->payload_len >= sizeof(perimetr_command_t)) {
        const perimetr_command_t *cmd =
            (const perimetr_command_t *)pkt->payload;
        apply_outputs(cmd->output_mask, cmd->pulse_ms);

        perimetr_ack_t ack = {
            .acked_seq = pkt->seq,
            .result = 0,
        };
        perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_ACK,
                             s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                             &ack, sizeof(ack));
        send_status(PERIMETR_MSG_STATUS, inputs);
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== ПЕРИМЕТР: Узел (%s) ===",
             perimetr_device_type_name(CONFIG_PERIMETR_NODE_TYPE));

    uint64_t in_mask = 0;
    uint64_t out_mask = 0;
    for (int i = 0; i < NODE_IO_COUNT; i++) {
        in_mask |= (1ULL << s_in_gpios[i]);
        out_mask |= (1ULL << s_out_gpios[i]);
    }
    const gpio_config_t in_cfg = {
        .pin_bit_mask = in_mask | (1ULL << NODE_BIND_GPIO),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_ENABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&in_cfg));
    const gpio_config_t out_cfg = {
        .pin_bit_mask = out_mask,
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&out_cfg));
    apply_outputs(0, 0);  /* старт всегда с выключенными выходами */

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES ||
        err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    }
    load_identity();

    ESP_ERROR_CHECK(esp_netif_init());
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        ESP_ERROR_CHECK(err);
    }
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    esp_wifi_set_channel(s_channel, WIFI_SECOND_CHAN_NONE);

    s_rx_queue = xQueueCreate(16, sizeof(perimetr_rx_item_t));
    ESP_ERROR_CHECK(perimetr_espnow_init(s_channel, s_rx_queue));
    if (s_my_id != 0) {
        perimetr_espnow_add_peer(s_brain_mac, s_channel, true);
    }

    uint8_t stable_inputs = read_inputs_raw();
    uint8_t candidate_inputs = stable_inputs;
    int candidate_count = 0;
    int64_t last_heartbeat_us = 0;
    int64_t bind_pressed_since = 0;

    if (s_my_id == 0) {
        ESP_LOGI(TAG, "Узел не привязан: нажми ПРИВЯЗКА на Мозге");
        pair_with_brain();
        send_status(PERIMETR_MSG_HEARTBEAT, stable_inputs);
    }

    while (true) {
        /* Команды из очереди, не блокируясь надолго. */
        perimetr_rx_item_t item;
        while (xQueueReceive(s_rx_queue, &item, 0) == pdTRUE) {
            handle_packet(&item, stable_inputs);
        }

        /* Антидребезг входов: значение должно продержаться 3 опроса по 20 мс. */
        uint8_t raw = read_inputs_raw();
        if (raw == candidate_inputs) {
            if (candidate_count < 3) {
                candidate_count++;
            }
        } else {
            candidate_inputs = raw;
            candidate_count = 0;
        }
        if (candidate_count >= 3 && stable_inputs != candidate_inputs) {
            stable_inputs = candidate_inputs;
            ESP_LOGI(TAG, "Входы изменились: 0x%02X", stable_inputs);
            send_status(PERIMETR_MSG_STATUS, stable_inputs);
        }

        /* Страховка выходов. */
        if (s_outputs_off_at_us != 0 &&
            esp_timer_get_time() > s_outputs_off_at_us) {
            ESP_LOGW(TAG, "Автоотключение выходов по таймеру безопасности");
            apply_outputs(0, 0);
            send_status(PERIMETR_MSG_STATUS, stable_inputs);
        }

        /* Кнопка привязки: держать 3 секунды. */
        if (gpio_get_level(NODE_BIND_GPIO) == 0) {
            if (bind_pressed_since == 0) {
                bind_pressed_since = esp_timer_get_time();
            } else if (esp_timer_get_time() - bind_pressed_since > 3000000) {
                bind_pressed_since = 0;
                pair_with_brain();
                send_status(PERIMETR_MSG_HEARTBEAT, stable_inputs);
            }
        } else {
            bind_pressed_since = 0;
        }

        if (esp_timer_get_time() - last_heartbeat_us > 60000000) {
            last_heartbeat_us = esp_timer_get_time();
            send_status(PERIMETR_MSG_HEARTBEAT, stable_inputs);
        }

        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
