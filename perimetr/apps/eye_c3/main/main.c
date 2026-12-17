/*
 * ПЕРИМЕТР: Глаз на ESP32-C3 + самая дешёвая фотоловушка.
 *
 * Алгоритм автора, шаг за шагом:
 *  1. PIR будит C3 из глубокого сна.
 *  2. C3 СРАЗУ шлёт тревогу Мозгу. Сирена не ждёт фото.
 *  3. C3 ждёт, пока активность PIR полностью пропадёт
 *     (тишина EYE_PIR_QUIET_MS подряд), а ловушка в это время
 *     пишет фото и видео на свою SD.
 *  4. Активность закончилась: C3 отрубает питание ловушки,
 *     забирает SD себе и неспеша передаёт все новые файлы Мозгу
 *     кусками, с дозапросом потерянных.
 *  5. Питание ловушке возвращается, C3 спит до следующего PIR.
 *
 * C3 кусками не давится: файл читается с SD по кусочку и шлётся,
 * весь JPEG/видео в памяти не лежит. PSRAM тут не нужна.
 */

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "app_config.h"
#include "driver/gpio.h"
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
#include "sdkconfig.h"
#include "trap_sd.h"

static const char *TAG = "eye_c3";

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

static bool wait_packet(uint8_t type, uint32_t timeout_ms,
                        perimetr_rx_item_t *out)
{
    int64_t deadline = esp_timer_get_time() + (int64_t)timeout_ms * 1000;
    while (esp_timer_get_time() < deadline) {
        if (xQueueReceive(s_rx_queue, out, pdMS_TO_TICKS(100)) == pdTRUE) {
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)out->data;
            if (pkt->type == type) {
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
        .device_type = PERIMETR_DEV_EYE,
        .fw_major = 3,
        .fw_minor = 1,
        .capabilities = 1,
    };
    for (uint8_t channel = 1; channel <= 13; channel++) {
        esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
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
            ESP_LOGI(TAG, "Привязан к Мозгу: ID %u, канал %u",
                     s_my_id, s_channel);
            return true;
        }
    }
    ESP_LOGW(TAG, "Мозг не нашёлся: открыто ли окно привязки кнопкой?");
    return false;
}

/* Ждать, пока PIR полностью замолчит. Ловушка в это время пишет. */
static void wait_pir_quiet(void)
{
    int64_t start = esp_timer_get_time();
    int64_t quiet_since = 0;
    ESP_LOGI(TAG, "Жду конца активности PIR, ловушка пишет фото и видео");
    while (true) {
        int64_t now = esp_timer_get_time();
        if (now - start > (int64_t)EYE_PIR_MAX_WAIT_MS * 1000) {
            ESP_LOGW(TAG, "Активность PIR дольше предела, забираю карту как есть");
            return;
        }
        if (gpio_get_level(EYE_PIR_GPIO) == 1 ||
            gpio_get_level(EYE_TAMPER_GPIO) == 1) {
            quiet_since = 0;  /* движение продолжается */
        } else {
            if (quiet_since == 0) {
                quiet_since = now;
            } else if (now - quiet_since > (int64_t)EYE_PIR_QUIET_MS * 1000) {
                ESP_LOGI(TAG, "Тишина %d мс: активность закончилась",
                         EYE_PIR_QUIET_MS);
                return;
            }
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}

static uint32_t file_crc32(FILE *f)
{
    uint32_t crc = 0xFFFFFFFF;
    uint8_t buf[512];
    size_t read;
    fseek(f, 0, SEEK_SET);
    while ((read = fread(buf, 1, sizeof(buf), f)) > 0) {
        for (size_t i = 0; i < read; i++) {
            crc ^= buf[i];
            for (int bit = 0; bit < 8; bit++) {
                crc = (crc & 1) ? (crc >> 1) ^ 0xEDB88320 : crc >> 1;
            }
        }
    }
    return crc ^ 0xFFFFFFFF;
}

/* Передать один файл Мозгу кусками с дозапросом потерянных. */
static bool send_file(const trap_file_t *file)
{
    if (file->size > EYE_FILE_MAX_SIZE) {
        ESP_LOGW(TAG, "Файл %s слишком большой (%lu байт), остаётся на карте",
                 file->name, (unsigned long)file->size);
        return false;
    }
    FILE *f = fopen(file->path, "rb");
    if (f == NULL) {
        return false;
    }
    uint32_t total_chunks =
        (file->size + PERIMETR_PHOTO_CHUNK - 1) / PERIMETR_PHOTO_CHUNK;
    uint16_t file_id = (uint16_t)(esp_timer_get_time() / 1000);

    perimetr_file_begin_t begin = {
        .file_id = file_id,
        .total_size = file->size,
        .total_chunks = total_chunks,
        .chunk_size = PERIMETR_PHOTO_CHUNK,
        .crc32 = file_crc32(f),
        .kind = file->kind,
    };
    strncpy(begin.name, file->name, sizeof(begin.name) - 1);
    perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_FILE_BEGIN,
                         s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                         &begin, sizeof(begin));
    vTaskDelay(pdMS_TO_TICKS(50));
    ESP_LOGI(TAG, "Передаю %s: %lu байт, %lu кусков, неспеша",
             file->name, (unsigned long)file->size,
             (unsigned long)total_chunks);

    bool *to_send = malloc(total_chunks);
    if (to_send == NULL) {
        fclose(f);
        return false;
    }
    memset(to_send, 1, total_chunks);
    bool done = false;

    for (int round = 0; round < EYE_FILE_MAX_ROUNDS && !done; round++) {
        int sent_in_window = 0;
        for (uint32_t i = 0; i < total_chunks; i++) {
            if (!to_send[i]) {
                continue;
            }
            perimetr_file_chunk_t chunk = {
                .file_id = file_id,
                .chunk_index = i,
            };
            fseek(f, (long)i * PERIMETR_PHOTO_CHUNK, SEEK_SET);
            size_t chunk_len = fread(chunk.data, 1, PERIMETR_PHOTO_CHUNK, f);
            if (chunk_len == 0) {
                continue;
            }
            perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_FILE_CHUNK,
                                 s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                                 &chunk, (uint16_t)(6 + chunk_len));
            vTaskDelay(pdMS_TO_TICKS(5));
            if (++sent_in_window >= EYE_FILE_WINDOW) {
                sent_in_window = 0;
                vTaskDelay(pdMS_TO_TICKS(30));
            }
        }

        perimetr_file_end_t end = {
            .file_id = file_id,
            .total_chunks = total_chunks,
        };
        perimetr_espnow_send(s_brain_mac, PERIMETR_MSG_FILE_END,
                             s_my_id, PERIMETR_BRAIN_ID, s_seq++,
                             &end, sizeof(end));

        int64_t deadline = esp_timer_get_time() + 5000000;
        bool got_nack = false;
        while (esp_timer_get_time() < deadline && !done && !got_nack) {
            perimetr_rx_item_t item;
            if (xQueueReceive(s_rx_queue, &item, pdMS_TO_TICKS(100)) != pdTRUE) {
                continue;
            }
            const perimetr_packet_t *pkt =
                (const perimetr_packet_t *)item.data;
            if (pkt->type == PERIMETR_MSG_FILE_DONE) {
                done = true;
            } else if (pkt->type == PERIMETR_MSG_FILE_NACK &&
                       pkt->payload_len >= sizeof(perimetr_file_nack_t)) {
                const perimetr_file_nack_t *nack =
                    (const perimetr_file_nack_t *)pkt->payload;
                memset(to_send, 0, total_chunks);
                uint32_t listed = nack->missing_count < PERIMETR_FILE_NACK_MAX
                                      ? nack->missing_count
                                      : PERIMETR_FILE_NACK_MAX;
                for (uint32_t i = 0; i < listed; i++) {
                    if (nack->missing[i] < total_chunks) {
                        to_send[nack->missing[i]] = true;
                    }
                }
                ESP_LOGI(TAG, "Досылаю %lu кусков, раунд %d",
                         (unsigned long)listed, round + 1);
                got_nack = true;
            }
        }
        if (!got_nack && !done) {
            break;  /* Мозг молчит: не жжём батареи, файл останется на карте */
        }
    }

    free(to_send);
    fclose(f);
    ESP_LOGI(TAG, "Файл %s: %s", file->name, done ? "передан" : "не передан");
    return done;
}

/* Маркер последнего переданного файла в NVS: имя + размер.
 * Часы ловушки могут врать, поэтому опираемся на порядок списка. */
static void load_marker(char *name, size_t name_len, uint32_t *size)
{
    name[0] = '\0';
    *size = 0;
    nvs_handle_t handle;
    if (nvs_open("eye", NVS_READONLY, &handle) == ESP_OK) {
        size_t len = name_len;
        nvs_get_str(handle, "last_file", name, &len);
        nvs_get_u32(handle, "last_size", size);
        nvs_close(handle);
    }
}

static void save_marker(const trap_file_t *file)
{
    nvs_handle_t handle;
    if (nvs_open("eye", NVS_READWRITE, &handle) == ESP_OK) {
        nvs_set_str(handle, "last_file", file->name);
        nvs_set_u32(handle, "last_size", file->size);
        nvs_commit(handle);
        nvs_close(handle);
    }
}

static void transfer_new_files(void)
{
    if (trap_sd_take_over() != ESP_OK) {
        return;
    }
    trap_file_t *files = calloc(TRAP_SD_MAX_FILES, sizeof(trap_file_t));
    if (files == NULL) {
        trap_sd_give_back();
        return;
    }
    int count = trap_sd_list_files(files, TRAP_SD_MAX_FILES);
    ESP_LOGI(TAG, "Файлов на карте: %d", count);

    char marker_name[48];
    uint32_t marker_size = 0;
    load_marker(marker_name, sizeof(marker_name), &marker_size);

    int start = 0;
    if (marker_name[0] != '\0') {
        for (int i = 0; i < count; i++) {
            if (strcmp(files[i].name, marker_name) == 0 &&
                files[i].size == marker_size) {
                start = i + 1;  /* всё до маркера уже передано */
                break;
            }
        }
    } else if (count > 2) {
        /* Первый запуск: не тащим всю старую карту по радио,
         * берём только два последних файла. */
        start = count - 2;
    }

    /* Сначала фото, потом видео: фото маленькое и главное для тревоги. */
    for (int pass = 0; pass < 2; pass++) {
        for (int i = start; i < count; i++) {
            bool is_photo = files[i].kind == 0;
            if ((pass == 0) != is_photo) {
                continue;
            }
            if (send_file(&files[i])) {
                save_marker(&files[i]);
            }
        }
    }

    free(files);
    trap_sd_give_back();
}

static void go_to_sleep(void)
{
    ESP_LOGI(TAG, "Глубокий сон до PIR, тампера или heartbeat");
    gpio_set_level(EYE_LED_GPIO, 0);
    /* У C3 нет ext1, как у S3: пробуждение по GPIO0..5 одной полярности. */
    esp_deep_sleep_enable_gpio_wakeup(
        (1ULL << EYE_PIR_GPIO) | (1ULL << EYE_TAMPER_GPIO),
        ESP_GPIO_WAKEUP_GPIO_HIGH);
    esp_sleep_enable_timer_wakeup((uint64_t)EYE_HEARTBEAT_S * 1000000ULL);
    esp_deep_sleep_start();
}

void app_main(void)
{
    ESP_LOGI(TAG, "=== ПЕРИМЕТР: Глаз C3 + фотоловушка ===");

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
    gpio_set_level(EYE_TRAP_POWER_GPIO, 1);
    gpio_set_level(EYE_SD_POWER_GPIO, 0);
    gpio_set_level(EYE_SD_BUS_EN_GPIO, 0);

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
    uint64_t wake_pins = esp_sleep_get_gpio_wakeup_status();
    bool tamper = (cause == ESP_SLEEP_WAKEUP_GPIO) &&
                  (wake_pins & (1ULL << EYE_TAMPER_GPIO));
    bool pir = (cause == ESP_SLEEP_WAKEUP_GPIO) &&
               (wake_pins & (1ULL << EYE_PIR_GPIO));

    if (tamper) {
        ESP_LOGE(TAG, "ВСКРЫТИЕ: тревога Мозгу немедленно");
        send_status(PERIMETR_MSG_TAMPER);
    } else if (pir) {
        ESP_LOGW(TAG, "PIR: тревога Мозгу немедленно");
        send_status(PERIMETR_MSG_TRIGGER);
    } else {
        ESP_LOGI(TAG, "Плановый heartbeat");
        send_status(PERIMETR_MSG_HEARTBEAT);
        go_to_sleep();
    }

    /* Тревога уже ушла. Теперь ждём конца активности, ловушка пишет,
     * потом забираем карту и неспеша передаём всё новое. */
    wait_pir_quiet();
    transfer_new_files();
    go_to_sleep();
}
