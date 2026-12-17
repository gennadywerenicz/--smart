/*
 * ПЕРИМЕТР: Чемодан-Мозг (ESP32-S3 N16R8).
 *
 * Дирижёр, а не свалка: панель - panel.c, реестр блоков - registry.c,
 * приём фото - photo_rx.c, Telegram - telegram.c, веб - web_status.c,
 * протокол и ESP-NOW - общий компонент perimetr_common.
 *
 * Принципы из ТЗ, зашитые в код:
 *  - тумблер ОХРАНА главнее бота: бот охрану не переключает вообще;
 *  - без интернета охрана, сирена и панель работают, фото сохраняется в FAT;
 *  - привязка нового блока только в окне 60 секунд после кнопки ПРИВЯЗКА;
 *  - callback ESP-NOW ничего тяжёлого не делает, всё через очередь.
 */

#include <stdio.h>
#include <string.h>

#include "app_config.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_timer.h"
#include "esp_vfs_fat.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs_flash.h"
#include "panel.h"
#include "perimetr_espnow.h"
#include "file_rx.h"
#include "photo_rx.h"
#include "registry.h"
#include "sdkconfig.h"
#include "telegram.h"
#include "web_status.h"

static const char *TAG = "brain";

static QueueHandle_t s_rx_queue;
static uint16_t s_seq;
static uint8_t s_channel = CONFIG_PERIMETR_CHANNEL;
static bool s_wifi_connected;

static volatile bool s_guard_on;
static volatile bool s_siren_allowed = true;
static volatile int64_t s_siren_until_us;
static volatile int64_t s_pairing_until_us;

static int64_t now_us(void)
{
    return esp_timer_get_time();
}

/* ---------- Wi-Fi ---------- */

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t event_id, void *event_data)
{
    (void)arg;
    if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        s_wifi_connected = false;
        ESP_LOGW(TAG, "Wi-Fi отключён, охрана продолжает работать локально");
        esp_wifi_connect();
    } else if (base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *event = (ip_event_got_ip_t *)event_data;
        ESP_LOGI(TAG, "Wi-Fi подключён, IP: " IPSTR, IP2STR(&event->ip_info.ip));
        s_wifi_connected = true;
        /* Канал ESP-NOW обязан совпадать с каналом роутера:
         * радио у ESP32 одно. Глаза узнают этот канал при привязке. */
        wifi_ap_record_t ap;
        if (esp_wifi_sta_get_ap_info(&ap) == ESP_OK) {
            s_channel = ap.primary;
            ESP_LOGI(TAG, "Канал Wi-Fi/ESP-NOW: %u", s_channel);
        }
    }
}

static esp_err_t wifi_init(void)
{
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK) {
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }

    bool have_home_wifi = strlen(CONFIG_PERIMETR_WIFI_SSID) > 0;
    if (have_home_wifi) {
        esp_netif_create_default_wifi_sta();
    } else {
        esp_netif_create_default_wifi_ap();
    }

    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init_cfg);
    if (err != ESP_OK) {
        return err;
    }
    esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID,
                               wifi_event_handler, NULL);
    esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP,
                               wifi_event_handler, NULL);

    if (have_home_wifi) {
        wifi_config_t cfg = {0};
        strncpy((char *)cfg.sta.ssid, CONFIG_PERIMETR_WIFI_SSID,
                sizeof(cfg.sta.ssid) - 1);
        strncpy((char *)cfg.sta.password, CONFIG_PERIMETR_WIFI_PASSWORD,
                sizeof(cfg.sta.password) - 1);
        cfg.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &cfg));
    } else {
        /* Точка настройки: только статус, паролей на странице нет. */
        wifi_config_t cfg = {
            .ap = {
                .ssid = "PERIMETR-SETUP",
                .ssid_len = 14,
                .channel = CONFIG_PERIMETR_CHANNEL,
                .password = "perimetr-setup",
                .max_connection = 2,
                .authmode = WIFI_AUTH_WPA2_PSK,
            },
        };
        s_channel = CONFIG_PERIMETR_CHANNEL;
        ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_AP));
        ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_AP, &cfg));
        ESP_LOGW(TAG, "Домашний Wi-Fi не задан: точка PERIMETR-SETUP, "
                      "пароль perimetr-setup (смени в коде перед продажей)");
    }
    return esp_wifi_start();
}

/* ---------- Команды Узлам ---------- */

static void send_command_to_node(brain_node_t *node, uint8_t mask,
                                 uint32_t pulse_ms)
{
    if (node == NULL) {
        ESP_LOGW(TAG, "Команда не отправлена: блок не привязан");
        return;
    }
    perimetr_espnow_add_peer(node->mac, s_channel, true);
    perimetr_command_t cmd = {
        .output_mask = mask,
        .pulse_ms = pulse_ms,
    };
    perimetr_espnow_send(node->mac, PERIMETR_MSG_COMMAND,
                         PERIMETR_BRAIN_ID, node->id, s_seq++,
                         &cmd, sizeof(cmd));
    ESP_LOGI(TAG, "Команда %s %u: маска 0x%02X, импульс %lu мс",
             perimetr_device_type_name(node->device_type), node->id,
             mask, (unsigned long)pulse_ms);
}

static void send_command_to_type(uint8_t device_type, uint8_t mask,
                                 uint32_t pulse_ms)
{
    send_command_to_node(registry_first_of_type(device_type), mask, pulse_ms);
}

/* ---------- Сирена ---------- */

static void siren_for_ms(uint32_t ms)
{
    if (!s_siren_allowed) {
        ESP_LOGI(TAG, "Сирена запрещена тумблером, только уведомление");
        return;
    }
    s_siren_until_us = now_us() + (int64_t)ms * 1000;
    panel_siren_set(true);
}

/* ---------- Фото: сохранение и Telegram ---------- */

static void handle_photo_complete(void)
{
    size_t len = 0;
    const uint8_t *jpeg = photo_rx_data(&len);
    uint8_t eye_id = photo_rx_eye_id();
    if (jpeg == NULL || len == 0) {
        return;
    }

    /* Сначала сохраняем в FAT: интернет может отсутствовать,
     * а фото ворюги терять нельзя. */
    char path[64];
    snprintf(path, sizeof(path), "/storage/eye%u_%lld.jpg",
             eye_id, (long long)(now_us() / 1000000));
    FILE *f = fopen(path, "wb");
    if (f != NULL) {
        fwrite(jpeg, 1, len, f);
        fclose(f);
        ESP_LOGI(TAG, "Фото сохранено: %s (%u байт)", path, (unsigned)len);
    }

    if (telegram_enabled() && s_wifi_connected) {
        char caption[64];
        snprintf(caption, sizeof(caption), "ПЕРИМЕТР: Глаз %u", eye_id);
        esp_err_t err = telegram_send_photo(jpeg, len, caption);
        if (err != ESP_OK) {
            ESP_LOGW(TAG, "Фото в Telegram не ушло (%s), файл сохранён локально",
                     esp_err_to_name(err));
        }
    }
    photo_rx_reset();
}

/* ---------- Обработка пакетов ESP-NOW ---------- */

static void handle_packet(const perimetr_rx_item_t *item)
{
    const perimetr_packet_t *pkt = (const perimetr_packet_t *)item->data;
    brain_node_t *node = registry_find_by_mac(item->mac);

    if (pkt->type == PERIMETR_MSG_DISCOVERY) {
        /* Привязка только в открытом окне. В исходном примере любой
         * сосед мог привязать свой блок в любой момент. */
        if (now_us() > s_pairing_until_us) {
            ESP_LOGW(TAG, "DISCOVERY вне окна привязки, игнорирую");
            return;
        }
        if (pkt->payload_len < sizeof(perimetr_discovery_t)) {
            return;
        }
        const perimetr_discovery_t *disc =
            (const perimetr_discovery_t *)pkt->payload;
        node = registry_add(item->mac, disc->device_type);
        if (node == NULL) {
            ESP_LOGW(TAG, "Реестр полон: 32 блока максимум");
            return;
        }
        perimetr_espnow_add_peer(item->mac, s_channel, true);
        perimetr_pair_ack_t ack = {
            .assigned_id = node->id,
            .channel = s_channel,
        };
        perimetr_espnow_send(item->mac, PERIMETR_MSG_PAIR_ACK,
                             PERIMETR_BRAIN_ID, node->id, s_seq++,
                             &ack, sizeof(ack));
        ESP_LOGI(TAG, "Привязан блок: %s, ID %u",
                 perimetr_device_type_name(node->device_type), node->id);
        if (telegram_enabled() && s_wifi_connected) {
            char text[96];
            snprintf(text, sizeof(text), "PERIMETR: novyj blok %s ID %u",
                     perimetr_device_type_name(node->device_type), node->id);
            telegram_send_text(text);
        }
        return;
    }

    if (node == NULL) {
        ESP_LOGW(TAG, "Пакет от непривязанного MAC, игнорирую");
        return;
    }
    registry_touch(node);

    switch (pkt->type) {
    case PERIMETR_MSG_TRIGGER:
        ESP_LOGW(TAG, "ДВИЖЕНИЕ: Глаз %u", node->id);
        if (s_guard_on) {
            siren_for_ms(BRAIN_SIREN_TRIGGER_MS);
            if (telegram_enabled() && s_wifi_connected) {
                char text[96];
                snprintf(text, sizeof(text),
                         "PERIMETR: DVIZHENIE! Glaz %u", node->id);
                telegram_send_text(text);
            }
        } else {
            ESP_LOGI(TAG, "Охрана выключена тумблером, триггер игнорируется");
        }
        break;

    case PERIMETR_MSG_TAMPER:
        ESP_LOGE(TAG, "ВСКРЫТИЕ: Глаз %u", node->id);
        siren_for_ms(BRAIN_SIREN_TAMPER_MS);  /* вскрытие - всегда тревога */
        if (telegram_enabled() && s_wifi_connected) {
            char text[96];
            snprintf(text, sizeof(text), "PERIMETR: VSKRYTIE Glaz %u!", node->id);
            telegram_send_text(text);
        }
        break;

    case PERIMETR_MSG_HEARTBEAT:
    case PERIMETR_MSG_STATUS:
        if (pkt->payload_len >= sizeof(perimetr_status_t)) {
            const perimetr_status_t *st =
                (const perimetr_status_t *)pkt->payload;
            node->inputs = st->inputs;
            node->outputs = st->outputs;
            node->battery_mv = st->battery_mv;
        }
        break;

    case PERIMETR_MSG_PHOTO_BEGIN:
        if (pkt->payload_len >= sizeof(perimetr_photo_begin_t)) {
            photo_rx_begin(node->id,
                           (const perimetr_photo_begin_t *)pkt->payload);
        }
        break;

    case PERIMETR_MSG_PHOTO_CHUNK:
        photo_rx_chunk((const perimetr_photo_chunk_t *)pkt->payload,
                       pkt->payload_len);
        break;

    case PERIMETR_MSG_PHOTO_END: {
        perimetr_photo_nack_t nack;
        int missing = photo_rx_finish(&nack);
        if (missing > 0) {
            perimetr_espnow_send(item->mac, PERIMETR_MSG_PHOTO_NACK,
                                 PERIMETR_BRAIN_ID, node->id, s_seq++,
                                 &nack, sizeof(nack));
        } else if (missing == 0) {
            perimetr_photo_end_t done = {
                .photo_id = nack.photo_id,
                .received_chunks = 0,
                .total_chunks = 0,
            };
            perimetr_espnow_send(item->mac, PERIMETR_MSG_PHOTO_DONE,
                                 PERIMETR_BRAIN_ID, node->id, s_seq++,
                                 &done, sizeof(done));
            handle_photo_complete();
        }
        break;
    }

    case PERIMETR_MSG_FILE_BEGIN:
        if (pkt->payload_len >= sizeof(perimetr_file_begin_t)) {
            file_rx_begin(node->id,
                          (const perimetr_file_begin_t *)pkt->payload);
        }
        break;

    case PERIMETR_MSG_FILE_CHUNK:
        file_rx_chunk((const perimetr_file_chunk_t *)pkt->payload,
                      pkt->payload_len);
        break;

    case PERIMETR_MSG_FILE_END: {
        perimetr_file_nack_t nack;
        int missing = file_rx_finish(&nack);
        if (missing > 0) {
            perimetr_espnow_send(item->mac, PERIMETR_MSG_FILE_NACK,
                                 PERIMETR_BRAIN_ID, node->id, s_seq++,
                                 &nack, sizeof(nack));
        } else if (missing == 0) {
            perimetr_file_end_t done = {
                .file_id = nack.file_id,
                .total_chunks = 0,
            };
            perimetr_espnow_send(item->mac, PERIMETR_MSG_FILE_DONE,
                                 PERIMETR_BRAIN_ID, node->id, s_seq++,
                                 &done, sizeof(done));
            /* Фото с ловушки сразу в Telegram, видео остаётся в FAT:
             * видео по ESP-NOW и так шло долго, в Telegram его место
             * владелец заберёт с Мозга сам. */
            if (file_rx_is_photo() && telegram_enabled() && s_wifi_connected) {
                FILE *f = fopen(file_rx_path(), "rb");
                if (f != NULL) {
                    fseek(f, 0, SEEK_END);
                    long size = ftell(f);
                    fseek(f, 0, SEEK_SET);
                    if (size > 0 && size < 2 * 1024 * 1024) {
                        uint8_t *jpeg = malloc(size);
                        if (jpeg != NULL &&
                            fread(jpeg, 1, size, f) == (size_t)size) {
                            char caption[64];
                            snprintf(caption, sizeof(caption),
                                     "ПЕРИМЕТР: Глаз %u", file_rx_eye_id());
                            telegram_send_photo(jpeg, size, caption);
                        }
                        free(jpeg);
                    }
                    fclose(f);
                }
            }
            file_rx_reset();
        }
        break;
    }

    case PERIMETR_MSG_ACK:
        ESP_LOGI(TAG, "ACK от %s %u",
                 perimetr_device_type_name(node->device_type), node->id);
        break;

    default:
        ESP_LOGW(TAG, "Неизвестный тип пакета %u", pkt->type);
        break;
    }
}

static void espnow_task(void *arg)
{
    (void)arg;
    perimetr_rx_item_t item;
    while (true) {
        if (xQueueReceive(s_rx_queue, &item, portMAX_DELAY) == pdTRUE) {
            handle_packet(&item);
        }
    }
}

/* ---------- Панель ---------- */

static void panel_task(void *arg)
{
    (void)arg;
    uint8_t previous = 0xFF;
    int64_t bind_pressed_since = 0;
    bool heater_on = false;

    while (true) {
        uint8_t value;
        if (panel_read(&value)) {
            /* Тумблеры: уровень, а не фронт. Видишь тумблер - видишь режим. */
            s_guard_on = !(value & (1 << PANEL_BIT_GUARD));
            s_siren_allowed = !(value & (1 << PANEL_BIT_SIREN));

            uint8_t pressed_edges = (uint8_t)(previous & ~value);
            if (pressed_edges & (1 << PANEL_BIT_GATES_BTN)) {
                /* Ворота: короткий импульс, как кнопка на приводе. */
                send_command_to_type(PERIMETR_DEV_GATES, 0x01, 1000);
            }
            if (pressed_edges & (1 << PANEL_BIT_HEATER_BTN)) {
                heater_on = !heater_on;
                /* ТЭН: максимум 30 минут одним нажатием, дальше сам выключится
                 * на стороне Узла. Забытый ТЭН - это пожар, а не удобство. */
                send_command_to_type(PERIMETR_DEV_HEATER,
                                     heater_on ? 0x01 : 0x00,
                                     heater_on ? 30 * 60 * 1000 : 0);
            }
            if (pressed_edges & (1 << PANEL_BIT_PHOTO_BTN)) {
                ESP_LOGI(TAG, "Кнопка ФОТО: запрос фото у Глаза пока не "
                              "реализован в протоколе, Глаз шлёт фото по PIR");
            }

            /* Привязка: держать кнопку 3 секунды. */
            if (!(value & (1 << PANEL_BIT_BIND_BTN))) {
                if (bind_pressed_since == 0) {
                    bind_pressed_since = now_us();
                } else if (now_us() - bind_pressed_since > 3000000) {
                    s_pairing_until_us = now_us() +
                                         (int64_t)BRAIN_PAIRING_WINDOW_MS * 1000;
                    bind_pressed_since = 0;
                    ESP_LOGI(TAG, "Окно привязки открыто на 60 секунд");
                }
            } else {
                bind_pressed_since = 0;
            }
            previous = value;
        }

        /* Светодиоды панели. */
        uint8_t leds = 0;
        if (s_wifi_connected) {
            leds |= (1 << LED_BIT_WIFI);
        }
        if (s_guard_on) {
            leds |= (1 << LED_BIT_GUARD);
        }
        if (s_siren_allowed) {
            leds |= (1 << LED_BIT_SIREN);
        }
        if (now_us() < s_pairing_until_us) {
            leds |= (1 << LED_BIT_ALARM);
        }
        int eye_index = 0;
        bool all_nodes_alive = registry_count() > 0;
        for (int i = 0; i < registry_count(); i++) {
            brain_node_t *node = registry_get(i);
            int64_t silent_s = (now_us() - node->last_seen_us) / 1000000;
            int64_t limit = (node->device_type == PERIMETR_DEV_EYE)
                                ? BRAIN_EYE_LOST_S
                                : BRAIN_NODE_LOST_S;
            bool alive = silent_s < limit;
            if (!alive) {
                all_nodes_alive = false;
            }
            if (node->device_type == PERIMETR_DEV_EYE && eye_index < 3) {
                if (alive) {
                    leds |= (1 << (LED_BIT_EYE1 + eye_index));
                }
                eye_index++;
            }
        }
        if (all_nodes_alive) {
            leds |= (1 << LED_BIT_NODES);
        }
        panel_set_leds(leds);

        /* Сирена выключается по дедлайну, а не delay() в callback. */
        if (s_siren_until_us != 0 && now_us() > s_siren_until_us) {
            s_siren_until_us = 0;
            panel_siren_set(false);
        }

        web_status_t status = {
            .guard_on = s_guard_on,
            .siren_allowed = s_siren_allowed,
            .wifi_connected = s_wifi_connected,
            .node_count = registry_count(),
        };
        web_status_update(&status);

        vTaskDelay(pdMS_TO_TICKS(200));
    }
}

/* ---------- Монитор пропавших блоков и Telegram-команд ---------- */

static void monitor_task(void *arg)
{
    (void)arg;
    while (true) {
        for (int i = 0; i < registry_count(); i++) {
            brain_node_t *node = registry_get(i);
            int64_t silent_s = (now_us() - node->last_seen_us) / 1000000;
            int64_t limit = (node->device_type == PERIMETR_DEV_EYE)
                                ? BRAIN_EYE_LOST_S
                                : BRAIN_NODE_LOST_S;
            if (silent_s > limit && !node->lost_notified) {
                node->lost_notified = true;
                ESP_LOGE(TAG, "%s %u пропал: тишина %lld секунд",
                         perimetr_device_type_name(node->device_type),
                         node->id, (long long)silent_s);
                if (telegram_enabled() && s_wifi_connected) {
                    char text[128];
                    snprintf(text, sizeof(text),
                             "PERIMETR: %s %u propal!",
                             perimetr_device_type_name(node->device_type),
                             node->id);
                    telegram_send_text(text);
                }
            }
        }

        if (telegram_enabled() && s_wifi_connected) {
            char cmd[32];
            if (telegram_poll_command(cmd, sizeof(cmd)) == ESP_OK) {
                ESP_LOGI(TAG, "Команда из Telegram: %s", cmd);
                if (strcmp(cmd, "/status") == 0) {
                    char text[256];
                    snprintf(text, sizeof(text),
                             "PERIMETR: ohrana %s, blokov %d",
                             s_guard_on ? "VKL" : "VYKL", registry_count());
                    telegram_send_text(text);
                } else if (strcmp(cmd, "/vorota") == 0) {
                    send_command_to_type(PERIMETR_DEV_GATES, 0x01, 1000);
                } else if (strcmp(cmd, "/nasos_on") == 0) {
                    send_command_to_type(PERIMETR_DEV_PUMP, 0x01, 0);
                } else if (strcmp(cmd, "/nasos_off") == 0) {
                    send_command_to_type(PERIMETR_DEV_PUMP, 0x00, 0);
                } else if (strcmp(cmd, "/svet_on") == 0) {
                    send_command_to_type(PERIMETR_DEV_LIGHT, 0x01, 0);
                } else if (strcmp(cmd, "/svet_off") == 0) {
                    send_command_to_type(PERIMETR_DEV_LIGHT, 0x00, 0);
                }
                /* Команд охраны здесь нет специально: тумблер главнее. */
            }
        }

        vTaskDelay(pdMS_TO_TICKS(5000));
    }
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== ПЕРИМЕТР: Чемодан-Мозг ===");

    ESP_ERROR_CHECK(registry_init());
    ESP_ERROR_CHECK(panel_siren_init());
    if (panel_init() != ESP_OK) {
        ESP_LOGW(TAG, "Панель PCF8574 не отвечает: проверь I2C и адреса 0x20/0x21");
    }

    /* FAT-хранилище фото. */
    static wl_handle_t wl_handle = WL_INVALID_HANDLE;
    const esp_vfs_fat_mount_config_t mount_cfg = {
        .max_files = 4,
        .format_if_mount_failed = true,
        .allocation_unit_size = CONFIG_WL_SECTOR_SIZE,
    };
    if (esp_vfs_fat_spiflash_mount_rw_wl("/storage", "storage",
                                         &mount_cfg, &wl_handle) != ESP_OK) {
        ESP_LOGW(TAG, "FAT-хранилище не смонтировалось, фото только в Telegram");
    }

    ESP_ERROR_CHECK(wifi_init());
    /* Даём STA время подключиться и узнать канал роутера. */
    vTaskDelay(pdMS_TO_TICKS(3000));

    s_rx_queue = xQueueCreate(32, sizeof(perimetr_rx_item_t));
    ESP_ERROR_CHECK(perimetr_espnow_init(s_channel, s_rx_queue));

    /* Peer-ы всех уже привязанных блоков: без этого отправка им не работает. */
    for (int i = 0; i < registry_count(); i++) {
        brain_node_t *node = registry_get(i);
        perimetr_espnow_add_peer(node->mac, s_channel, true);
    }

    if (web_status_start() != ESP_OK) {
        ESP_LOGW(TAG, "Веб-статус не запустился");
    }

    xTaskCreate(espnow_task, "espnow", 8192, NULL, 6, NULL);
    xTaskCreate(panel_task, "panel", 4096, NULL, 5, NULL);
    xTaskCreate(monitor_task, "monitor", 8192, NULL, 4, NULL);

    ESP_LOGI(TAG, "Мозг готов. Блоков привязано: %d, канал: %u",
             registry_count(), s_channel);
}
