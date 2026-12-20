#include "eye_espnow.h"
#include <string.h>
#include "esp_check.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "nvs_flash.h"

static uint8_t s_peer_mac[6];

esp_err_t eye_espnow_init(uint8_t channel, const uint8_t peer_mac[6])
{
    if (!peer_mac || channel == 0 || channel > 14) return ESP_ERR_INVALID_ARG;
    memcpy(s_peer_mac, peer_mac, sizeof(s_peer_mac));
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        /* Образец повторяет официальный пример. В рабочем устройстве
         * стирание NVS должно быть явным решением проекта. */
        ESP_RETURN_ON_ERROR(nvs_flash_erase(), "eye_espnow", "nvs erase");
        ret = nvs_flash_init();
    }
    ESP_RETURN_ON_ERROR(ret, "eye_espnow", "nvs init");
    ESP_RETURN_ON_ERROR(esp_netif_init(), "eye_espnow", "netif");
    ESP_RETURN_ON_ERROR(esp_event_loop_create_default(), "eye_espnow", "event loop");
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_RETURN_ON_ERROR(esp_wifi_init(&cfg), "eye_espnow", "wifi init");
    ESP_RETURN_ON_ERROR(esp_wifi_set_storage(WIFI_STORAGE_RAM), "eye_espnow", "wifi storage");
    ESP_RETURN_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), "eye_espnow", "wifi mode");
    ESP_RETURN_ON_ERROR(esp_wifi_start(), "eye_espnow", "wifi start");
    ESP_RETURN_ON_ERROR(esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE), "eye_espnow", "wifi channel");
    ESP_RETURN_ON_ERROR(esp_now_init(), "eye_espnow", "esp-now init");
    esp_now_peer_info_t peer = {.channel = channel, .ifidx = ESP_IF_WIFI_STA, .encrypt = false};
    memcpy(peer.peer_addr, s_peer_mac, sizeof(peer.peer_addr));
    return esp_now_add_peer(&peer);
}

esp_err_t eye_espnow_send_motion(void)
{
    const uint8_t packet[4] = {1, 0, 0, 0};
    return esp_now_send(s_peer_mac, packet, sizeof(packet));
}
