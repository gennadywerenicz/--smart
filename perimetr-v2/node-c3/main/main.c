/*
 * ПЕРИМЕТР v2: узел ESP32-C3.
 * PIR и геркон -> событие по ESP-NOW шлюзу у базы, heartbeat раз
 * в минуту. Скелет, на железе не проверялся.
 * Идея: Геннадий Веренич. Реализация: Muse.
 */
#include <string.h>

#include "app_config.h"
#include "driver/gpio.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

static const char *TAG = "node2";
static uint8_t s_gateway_mac[6] = GATEWAY_MAC;
static uint16_t s_seq;

/* Пакет события: магия, узел, тип, состояние, порядковый номер. */
typedef struct __attribute__((packed)) {
    uint8_t magic;   /* 0x50 'P' */
    uint8_t node_id;
    uint8_t kind;    /* 1 PIR, 2 геркон, 3 heartbeat */
    uint8_t state;
    uint16_t seq;
} event_packet_t;

static void send_event(uint8_t kind, uint8_t state)
{
    event_packet_t pkt = {.magic = 0x50, .node_id = NODE_ID,
                          .kind = kind, .state = state, .seq = ++s_seq};
    esp_now_send(s_gateway_mac, (uint8_t *)&pkt, sizeof(pkt));
    ESP_LOGI(TAG, "event kind=%d state=%d seq=%d", kind, state, pkt.seq);
}

static int read_debounced(gpio_num_t pin, int last)
{
    int level = gpio_get_level(pin);
    if (level != last) {
        vTaskDelay(pdMS_TO_TICKS(DEBOUNCE_MS));
        level = gpio_get_level(pin);
    }
    return level;
}

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());
    ESP_ERROR_CHECK(esp_netif_init());
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&cfg));
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_start());
    ESP_ERROR_CHECK(esp_wifi_set_channel(NODE_CHANNEL, WIFI_SECOND_CHAN_NONE));
    ESP_ERROR_CHECK(esp_now_init());

    esp_now_peer_info_t peer = {.channel = NODE_CHANNEL, .encrypt = false};
    memcpy(peer.peer_addr, s_gateway_mac, 6);
    ESP_ERROR_CHECK(esp_now_add_peer(&peer));

    gpio_config_t io = {.pin_bit_mask = (1ULL << PIR_GPIO) | (1ULL << REED_GPIO),
                        .mode = GPIO_MODE_INPUT,
                        .pull_up_en = GPIO_PULLUP_ENABLE};
    ESP_ERROR_CHECK(gpio_config(&io));

    int pir = gpio_get_level(PIR_GPIO);
    int reed = gpio_get_level(REED_GPIO);
    TickType_t last_heartbeat = xTaskGetTickCount();
    send_event(3, 1);

    while (1) {
        int pir_now = read_debounced(PIR_GPIO, pir);
        if (pir_now != pir) {
            pir = pir_now;
            send_event(1, pir);
        }
        int reed_now = read_debounced(REED_GPIO, reed);
        if (reed_now != reed) {
            reed = reed_now;
            send_event(2, reed);
        }
        if (xTaskGetTickCount() - last_heartbeat >= pdMS_TO_TICKS(HEARTBEAT_MS)) {
            last_heartbeat = xTaskGetTickCount();
            send_event(3, 1);
        }
        vTaskDelay(pdMS_TO_TICKS(20));
    }
}
