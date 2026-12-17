/*
 * ПЕРИМЕТР: Глаз (ESP32-S3 + фотоловушка).
 *
 * Глаз почти всегда спит. Просыпается от PIR, тампера или раз в 6 часов,
 * докладывает Мозгу, при триггере забирает фото с SD ловушки и шлёт его
 * кусками с дозапросом потерянных, потом снова спит.
 *
 * Почему S3, а не C3, как в исходном примере: дело не в том, что C3
 * "поперхнётся кусками" - куски маленькие. Дело в запасе RAM под буфер
 * фото, скорости SD/SPI и USB для отладки. Платишь за это потреблением
 * в активном режиме и ценой модуля; в глубоком сне разница мала,
 * если плата без лишних потребителей на 3.3V.
 */

#include <stdlib.h>
#include <string.h>

#include "app_config.h"
#include "driver/gpio.h"
#include "driver/rtc_io.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_sleep.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "perimetr_espnow.h"
#include "sd_photo.h"
#include "sdkconfig.h"

static const char *TAG = "eye";

static QueueHandle_t s_rx_queue;
static uint8_t s_my_id;
static uint8_t s_brain_mac[6];
static uint8_t s_channel = CONFIG_PERIMETR_CHANNEL;
static uint16_t s_seq;

static void load_identity(void)
{
    nvs_handle_t handle;
    if (nvs_open("eye", NVS_READONLY, &handle) == ESP_OK) {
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
    if (nvs_open("eye", NVS_READWRITE, &handle) == ESP_OK) {
        nvs_set_u8(handle, "id", s_my_id);
        nvs_set_u8(handle, "channel", s_channel);
        nvs_set_blob(handle, "brain", s_brain_mac, sizeof(s_brain_mac));
        nvs_commit(handle);
        nvs_close(handle);
    }
}

static uint16_t read_battery_mv(void)
{
    /* Делитель 1:2 на GPIO1: напряжение батареи = измеренное * 2.
     * Без калибровки это оценка, а не точный вольтметр. */
    adc_oneshot_unit_handle_t adc = NULL;
    const adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    if (adc_oneshot_new_unit(&unit_cfg, &adc) != ESP_OK) {
        return 0;
    }
    const adc_oneshot_chan_cfg_t chan_cfg = {
        .bitwidth = ADC_BITWIDTH_DEFAULT,
        .atten = ADC_ATTEN_DB_12,
    };
    adc_oneshot_config_channel(adc, EYE_BATTERY_ADC_CHANNEL, &chan_cfg);
    int raw = 0;
    adc_oneshot_read(adc, EYE_BATTERY_ADC_CHANNEL, &raw);
    adc_oneshot_del_unit(adc);
    return (uint16_t)(raw * 3300 / 4095 * 2);
}

static esp_err_t wifi_sta_init(uint8_t channel)
{
    esp_err_t err = esp_netif_init();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) {
        return err;
    }
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    err = esp_wifi_init(&init_cfg);
    if (err != ESP_OK) {
        return err;
    }
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    err = esp_wifi_start();
    if (err != ESP_OK) {
        return err;
    }
    /* ESP-NOW живёт на канале Wi-Fi. Глаз не подключается к роутеру,
     * он просто встаёт на канал Мозга, узнанный при привязке. */
    return esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
}

static void send_status(uint8_t type)
{
    perimetr_status_t status = {
        .battery_mv = read_battery_mv(),
        .inputs = 0,
        .outputs = 0,
        .uptime_s = (uint32_t)(esp_timer_get_time() / 1000000),
    };
    perimetr_espnow_send(s_brain_mac, type, s_my_id, PERIMETR_BRAIN_ID,
                         s_seq++, &status, sizeof(status));
}

/* Ждать пакет нужного типа максимум timeout_ms. */
static bool wait_packet(uint8_t type, uint32_t timeout_ms,
                        perimetr_rx_item_t *out)
{
    int64_t deadline = esp_timer_get_time() + (int64_t)timeout_ms * 1000;
    while (esp_timer_get_time() < deadline) {
        TickType_t wait = pdMS_TO_TICKS(100);
        if (xQueueReceive(s_rx_queue, out, wait) == pdTRUE) {
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)out->data;
            if (pkt->type == type) {
                return true;
            }
        }
    }
    return false;
}

/* Привязка: сканируем каналы 1..13, на каждом кричим DISCOVERY.
 * Мозг отвечает только если у него открыто окно привязки кнопкой. */
static bool pair_with_brain(void)
{
    static const uint8_t broadcast[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    perimetr_discovery_t disc = {
        .device_type = PERIMETR_DEV_EYE,
        .fw_major = 3,
        .fw_minor = 0,
        .capabilities = 1,  /* умеет фото */
    };

    for (uint8_t channel = 1; channel <= 13; channel++) {
        esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
        /* Broadcast-peer пересоздаётся под канал в транспорте при init,
         * здесь просто шлём: peer с каналом 0 использует текущий канал. */
        perimetr_espnow_send(broadcast, PERIMETR_MSG_DISCOVERY,
                             0, PERIMETR_BROADCAST_ID, s_seq++,
                             &disc, sizeof(disc));
        perimetr_rx_item_t item;
        if (wait_packet(PERIMETR_MSG_PAIR_ACK, 700, &item)) {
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
            ESP_LOGI(TAG, "Привязан к Мозгу: мой ID %u, канал %u",
                     s_my_id, s_channel);
            return true;
        }
    }
    ESP_LOGW(TAG, "Мозг не нашёлся: открыто ли окно привязки кнопкой?");
    return false;
}

/* Отправка фото окнами с дозапросом потерянных кусков. */
static void send_photo(const uint8_t *jpeg, size_t len)
{
    uint16_t total_chunks =
        (uint16_t)((len + PERIMETR_PHOTO_CHUNK - 1) / PERIMETR_PHOTO_CHUNK);
    uint16_t photo_id = (uint16_t)(esp_timer_get_time() / 1000);

    perimetr_photo_begin_t begin = {
        .photo_id = photo_id,
        .total_size = (uint32_t)len,
        .total_chunks = total_chunks,
        .chunk_size = PERIMETR_PHOTO_CHUNK,
        .crc32 = perimetr_crc32(jpeg, len),
    };
    perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_PHOTO_BEGIN,
                         s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                         &begin, sizeof(begin));
    vTaskDelay(pdMS_TO_TICKS(50));

    /* Список кусков к отправке: сначала все, потом только потерянные. */
    bool *to_send = malloc(total_chunks);
    if (to_send == NULL) {
        return;
    }
    memset(to_send, 1, total_chunks);

    for (int round = 0; round < EYE_PHOTO_MAX_ROUNDS; round++) {
        int sent_in_window = 0;
        for (uint16_t i = 0; i < total_chunks; i++) {
            if (!to_send[i]) {
                continue;
            }
            perimetr_photo_chunk_t chunk = {
                .photo_id = photo_id,
                .chunk_index = i,
            };
            size_t offset = (size_t)i * PERIMETR_PHOTO_CHUNK;
            size_t chunk_len = len - offset;
            if (chunk_len > PERIMETR_PHOTO_CHUNK) {
                chunk_len = PERIMETR_PHOTO_CHUNK;
            }
            memcpy(chunk.data, jpeg + offset, chunk_len);
            perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_PHOTO_CHUNK,
                                 s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                                 &chunk, (uint16_t)(4 + chunk_len));
            /* Пауза между кусками: ESP-NOW без неё захлёбывается
             * и потери растут, а не падают. */
            vTaskDelay(pdMS_TO_TICKS(5));
            if (++sent_in_window >= EYE_PHOTO_WINDOW) {
                sent_in_window = 0;
                vTaskDelay(pdMS_TO_TICKS(30));
            }
        }

        perimetr_photo_end_t end = {
            .photo_id = photo_id,
            .received_chunks = 0,
            .total_chunks = total_chunks,
        };
        perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_PHOTO_END,
                             s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                             &end, sizeof(end));

        perimetr_rx_item_t item;
        if (wait_packet(PERIMETR_MSG_PHOTO_DONE, 3000, &item)) {
            ESP_LOGI(TAG, "Мозг принял фото целиком");
            break;
        }
        /* Ищем NACK в очереди ещё немного. */
        bool got_nack = false;
        int64_t deadline = esp_timer_get_time() + 2000000;
        while (esp_timer_get_time() < deadline) {
            if (xQueueReceive(s_rx_queue, &item, pdMS_TO_TICKS(100)) != pdTRUE) {
                continue;
            }
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)item.data;
            if (pkt->type == PERIMETR_MSG_PHOTO_DONE) {
                got_nack = false;
                round = EYE_PHOTO_MAX_ROUNDS;
                break;
            }
            if (pkt->type == PERIMETR_MSG_PHOTO_NACK &&
                pkt->payload_len >= sizeof(perimetr_photo_nack_t)) {
                const perimetr_photo_nack_t *nack =
                    (const perimetr_photo_nack_t *)pkt->payload;
                memset(to_send, 0, total_chunks);
                int listed = nack->missing_count < PERIMETR_NACK_MAX
                                 ? nack->missing_count
                                 : PERIMETR_NACK_MAX;
                for (int i = 0; i < listed; i++) {
                    if (nack->missing[i] < total_chunks) {
                        to_send[nack->missing[i]] = true;
                    }
                }
                ESP_LOGI(TAG, "Досылаю %d потерянных кусков, раунд %d",
                         listed, round + 1);
                got_nack = true;
                break;
            }
        }
        if (!got_nack) {
            break;
        }
    }
    free(to_send);
}

static void go_to_sleep(void)
{
    ESP_LOGI(TAG, "Глубокий сон: PIR, тампер или %d часов",
             EYE_HEARTBEAT_S / 3600);
    gpio_set_level(EYE_LED_GPIO, 0);

    /* ext1: несколько RTC-пинов, одна полярность - высокий уровень.
     * В исходном примере включался ext1, а проверялся EXT0,
     * поэтому триггер никогда не срабатывал. */
    rtc_gpio_pulldown_en(EYE_PIR_GPIO);
    rtc_gpio_pulldown_en(EYE_TAMPER_GPIO);
    esp_sleep_enable_ext1_wakeup_io(
        (1ULL << EYE_PIR_GPIO) | (1ULL << EYE_TAMPER_GPIO),
        ESP_EXT1_WAKEUP_ANY_HIGH);
    esp_sleep_enable_timer_wakeup((uint64_t)EYE_HEARTBEAT_S * 1000000ULL);
    esp_deep_sleep_start();
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== ПЕРИМЕТР: Глаз ===");

    const gpio_config_t out_cfg = {
        .pin_bit_mask = (1ULL << EYE_LED_GPIO) |
                        (1ULL << EYE_TRAP_POWER_GPIO) |
                        (1ULL << EYE_SD_POWER_GPIO) |
                        (1ULL << EYE_SD_BUS_EN_GPIO),
        .mode = GPIO_MODE_OUTPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_DISABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&out_cfg));
    gpio_set_level(EYE_LED_GPIO, 1);
    gpio_set_level(EYE_TRAP_POWER_GPIO, 1);   /* ловушка включена */
    gpio_set_level(EYE_SD_POWER_GPIO, 0);     /* SD питается от ловушки */
    gpio_set_level(EYE_SD_BUS_EN_GPIO, 0);    /* SPI-линии отключены от Глаза */

    const gpio_config_t in_cfg = {
        .pin_bit_mask = (1ULL << EYE_PIR_GPIO) |
                        (1ULL << EYE_TAMPER_GPIO) |
                        (1ULL << EYE_BIND_GPIO),
        .mode = GPIO_MODE_INPUT,
        .pull_up_en = GPIO_PULLUP_DISABLE,
        .pull_down_en = GPIO_PULLDOWN_ENABLE,
        .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_ERROR_CHECK(gpio_config(&in_cfg));
    /* Кнопка привязки на GND: ей нужен pull-up, а не pull-down. */
    gpio_set_pull_mode(EYE_BIND_GPIO, GPIO_PULLUP_ONLY);

    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES ||
        err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    }
    load_identity();

    ESP_ERROR_CHECK(wifi_sta_init(s_channel));
    s_rx_queue = xQueueCreate(16, sizeof(perimetr_rx_item_t));
    ESP_ERROR_CHECK(perimetr_espnow_init(s_channel, s_rx_queue));
    if (s_my_id != 0) {
        perimetr_espnow_add_peer(s_brain_mac, s_channel, true);
    }

    /* Привязка: кнопка зажата при старте или блок ещё не привязан. */
    if (gpio_get_level(EYE_BIND_GPIO) == 0 || s_my_id == 0) {
        ESP_LOGI(TAG, "Режим привязки: нажми ПРИВЯЗКА на Мозге");
        if (pair_with_brain()) {
            esp_wifi_set_channel(s_channel, WIFI_SECOND_CHAN_NONE);
            perimetr_espnow_add_peer(s_brain_mac, s_channel, true);
            send_status(PERIMETR_MSG_HEARTBEAT);
        }
        go_to_sleep();
    }

    esp_sleep_wakeup_cause_t cause = esp_sleep_get_wakeup_cause();
    uint64_t wake_pins = esp_sleep_get_ext1_wakeup_status();
    bool tamper = (cause == ESP_SLEEP_WAKEUP_EXT1) &&
                  (wake_pins & (1ULL << EYE_TAMPER_GPIO));
    bool pir = (cause == ESP_SLEEP_WAKEUP_EXT1) &&
               (wake_pins & (1ULL << EYE_PIR_GPIO));

    if (tamper) {
        ESP_LOGE(TAG, "ВСКРЫТИЕ крышки");
        send_status(PERIMETR_MSG_TAMPER);
    } else if (pir) {
        ESP_LOGW(TAG, "Движение по PIR");
        send_status(PERIMETR_MSG_TRIGGER);
    } else {
        ESP_LOGI(TAG, "Плановый heartbeat");
        send_status(PERIMETR_MSG_HEARTBEAT);
        go_to_sleep();
    }

    /* Триггер/вскрытие: сначала доклад Мозгу, потом фото.
     * Сирена не должна ждать, пока мы возимся с SD. */
    vTaskDelay(pdMS_TO_TICKS(200));
    uint8_t *jpeg = NULL;
    size_t jpeg_len = 0;
    err = sd_photo_read_latest(&jpeg, &jpeg_len);
    if (err == ESP_OK) {
        ESP_LOGI(TAG, "Фото с SD: %u байт, отправляю Мозгу",
                 (unsigned)jpeg_len);
        send_photo(jpeg, jpeg_len);
        free(jpeg);
    } else {
        ESP_LOGW(TAG, "Фото получить не удалось: %s", esp_err_to_name(err));
    }

    go_to_sleep();
}
