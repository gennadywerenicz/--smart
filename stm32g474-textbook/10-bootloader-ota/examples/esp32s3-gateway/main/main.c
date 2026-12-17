/*
 * ESP32-S3 шлюз OTA для Nucleo-G474RE: только транспорт.
 *
 * G474 сам радио не имеет. Шлюз скачивает образ по HTTPS и передаёт его
 * по UART кусками в приёмник модуля 10 (ota_receiver.h): манифест,
 * данные до 1024 байт с seq/offset/CRC16, finish; каждый кадр ждёт ACK
 * с next_offset. Отказ, зависание или перезагрузка шлюза портят только
 * неактивный слот G474: подтверждённый образ продолжает запускаться.
 *
 * Доверие образу шлюз не устанавливает. CRC32 здесь и в манифесте —
 * целостность, не подлинность. В серьёзном проекте манифест несёт
 * подпись образа, а проверяет её G474 своим открытым ключом в
 * verify_image(); шлюз и канал при этом недоверенные.
 *
 * Секретов в коде нет: SSID/пароль/URL и метаданные образа берутся из
 * NVS (namespace ota_gw) или menuconfig. sdkconfig с паролем в Git не
 * кладут. Триггер в скелете — один запуск при старте; в изделии это
 * режим обслуживания/команда/расписание, а не каждая загрузка.
 */
#include <stdbool.h>
#include <stdint.h>
#include <string.h>

#include "driver/uart.h"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_rom_crc.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"
#include "sdkconfig.h"

static const char *TAG = "ota_gw";

/* Протокол приёмника G474, см. ../ota_receiver.h. */
#define OTA_CHUNK_MAX 1024U
#define OTA_HEADER_SIZE 13U
#define OTA_ACK_SIZE (OTA_HEADER_SIZE + 5U)
#define OTA_MSG_MANIFEST 1U
#define OTA_MSG_DATA 2U
#define OTA_MSG_FINISH 3U
#define OTA_MSG_ABORT 4U
#define OTA_MSG_ACK 0x81U
/* Статусы ota_status_t приёмника. */
#define OTA_ST_OK 0U
#define OTA_ST_ERR_STATE 2U
#define OTA_ST_ERR_OFFSET 3U

#define SLOT_MAX_SIZE (216U * 1024U)
#define FRAME_RETRIES 5U
#define SESSION_ATTEMPTS 3U

typedef struct {
    char ssid[33];
    char pass[65];
    char url[256];
    uint32_t image_size;
    uint32_t image_crc32;
    uint32_t image_version;
} gw_config_t;

static EventGroupHandle_t s_wifi_events;
#define WIFI_CONNECTED_BIT BIT0
#define WIFI_FAIL_BIT BIT1
static int s_wifi_retries;

static uint16_t crc16_update(uint16_t crc, const uint8_t *data, size_t len)
{
    for (size_t i = 0; i < len; i++) {
        crc ^= (uint16_t)data[i] << 8;
        for (unsigned bit = 0; bit < 8U; bit++) {
            crc = (crc & 0x8000U) ? (uint16_t)((crc << 1) ^ 0x1021U)
                                  : (uint16_t)(crc << 1);
        }
    }
    return crc;
}

static void put16(uint8_t *p, uint16_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
}

static void put32(uint8_t *p, uint32_t v)
{
    p[0] = (uint8_t)v;
    p[1] = (uint8_t)(v >> 8);
    p[2] = (uint8_t)(v >> 16);
    p[3] = (uint8_t)(v >> 24);
}

static uint16_t get16(const uint8_t *p)
{
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t get32(const uint8_t *p)
{
    return (uint32_t)p[0] | ((uint32_t)p[1] << 8) |
           ((uint32_t)p[2] << 16) | ((uint32_t)p[3] << 24);
}

static size_t build_frame(uint8_t *out, uint8_t type, uint16_t seq,
                          uint32_t offset, const uint8_t *payload,
                          uint16_t len)
{
    out[0] = 'O';
    out[1] = 'T';
    out[2] = type;
    put16(&out[3], seq);
    put32(&out[5], offset);
    put16(&out[9], len);
    uint16_t crc = crc16_update(0xFFFFU, &out[2], 9U);
    if (len > 0U) {
        memcpy(&out[OTA_HEADER_SIZE], payload, len);
        crc = crc16_update(crc, payload, len);
    }
    put16(&out[11], crc);
    return OTA_HEADER_SIZE + len;
}

/* Один кадр и ожидание ACK. Таймаут манифеста большой: G474 стирает
 * неактивный слот (108 страниц по 2 KiB) до ответа. */
static bool exchange(const uint8_t *frame, size_t frame_len, uint16_t seq,
                     uint32_t timeout_ms, uint8_t *status,
                     uint32_t *next_offset)
{
    uart_flush_input(UART_NUM_1);
    if (uart_write_bytes(UART_NUM_1, frame, frame_len) != (int)frame_len) {
        return false;
    }
    uint8_t ack[OTA_ACK_SIZE];
    size_t got = 0;
    TickType_t deadline = xTaskGetTickCount() + pdMS_TO_TICKS(timeout_ms);
    while (got < sizeof(ack) && xTaskGetTickCount() < deadline) {
        int n = uart_read_bytes(UART_NUM_1, &ack[got], sizeof(ack) - got,
                                pdMS_TO_TICKS(100));
        if (n > 0) {
            got += (size_t)n;
        }
    }
    if (got != sizeof(ack) || ack[0] != 'O' || ack[1] != 'T' ||
        ack[2] != OTA_MSG_ACK || get16(&ack[3]) != seq ||
        get16(&ack[9]) != 5U) {
        return false;
    }
    uint16_t crc = crc16_update(0xFFFFU, &ack[2], 9U);
    crc = crc16_update(crc, &ack[OTA_HEADER_SIZE], 5U);
    if (crc != get16(&ack[11])) {
        return false;
    }
    *status = ack[OTA_HEADER_SIZE];
    *next_offset = get32(&ack[OTA_HEADER_SIZE + 1U]);
    return true;
}

static void send_abort_best_effort(void)
{
    uint8_t frame[OTA_HEADER_SIZE];
    size_t len = build_frame(frame, OTA_MSG_ABORT, 0U, 0U, NULL, 0U);
    uint8_t status;
    uint32_t next;
    (void)exchange(frame, len, 0U, 1000U, &status, &next);
}

/* Одна сессия: скачать образ потоком и передать G474. Образ целиком в
 * RAM шлюза не кладётся: кусок 1024 байт, CRC32 считается на ходу и
 * сверяется с метаданными до finish. Докачки после перезагрузки шлюза
 * протокол не обещает: сессия начинается с манифеста, G474 стирает
 * неактивный слот заново. Это идемпотентный перезапуск, не кирпич. */
static bool run_session(const gw_config_t *cfg)
{
    esp_http_client_config_t http_cfg = {
        .url = cfg->url,
        .timeout_ms = 10000,
        .buffer_size = 2048,
        .crt_bundle_attach = esp_crt_bundle_attach,
    };
    esp_http_client_handle_t http = esp_http_client_init(&http_cfg);
    if (http == NULL) {
        return false;
    }
    bool ok = false;
    static uint8_t frame[OTA_HEADER_SIZE + OTA_CHUNK_MAX];
    static uint8_t chunk[OTA_CHUNK_MAX];

    if (esp_http_client_open(http, 0) != ESP_OK) {
        ESP_LOGE(TAG, "http open failed");
        goto out;
    }
    int64_t content_len = esp_http_client_fetch_headers(http);
    if (esp_http_client_get_status_code(http) != 200 ||
        content_len != (int64_t)cfg->image_size) {
        ESP_LOGE(TAG, "bad status/length: %d / %lld, expected %lu",
                 esp_http_client_get_status_code(http),
                 (long long)content_len, (unsigned long)cfg->image_size);
        goto out;
    }

    uint8_t manifest[12];
    put32(&manifest[0], cfg->image_size);
    put32(&manifest[4], cfg->image_crc32);
    put32(&manifest[8], cfg->image_version);
    size_t flen = build_frame(frame, OTA_MSG_MANIFEST, 0U, 0U, manifest,
                              sizeof(manifest));
    uint8_t status;
    uint32_t next;
    if (!exchange(frame, flen, 0U, 15000U, &status, &next) ||
        status != OTA_ST_OK || next != 0U) {
        ESP_LOGE(TAG, "manifest rejected or no ACK");
        goto out;
    }

    uint32_t offset = 0;
    uint32_t crc32 = 0;
    uint16_t seq = 1U;
    while (offset < cfg->image_size) {
        uint32_t want = cfg->image_size - offset;
        if (want > OTA_CHUNK_MAX) {
            want = OTA_CHUNK_MAX;
        }
        uint32_t filled = 0;
        while (filled < want) {
            int n = esp_http_client_read(http, (char *)&chunk[filled],
                                         (int)(want - filled));
            if (n <= 0) {
                ESP_LOGE(TAG, "http read failed at %lu",
                         (unsigned long)offset);
                goto out;
            }
            filled += (uint32_t)n;
        }
        crc32 = esp_rom_crc32_le(crc32, chunk, want);
        flen = build_frame(frame, OTA_MSG_DATA, seq, offset, chunk,
                           (uint16_t)want);
        bool chunk_ok = false;
        for (unsigned attempt = 0; attempt < FRAME_RETRIES && !chunk_ok;
             attempt++) {
            if (!exchange(frame, flen, seq, 3000U, &status, &next)) {
                continue; /* ACK потерян: повтор того же кадра */
            }
            /* Идемпотентность: если прошлый ACK потерялся, кусок уже
             * записан, приёмник ответит ERR_OFFSET с next_offset за
             * этим куском. Это успех, а не ошибка. */
            if (next == offset + want &&
                (status == OTA_ST_OK || status == OTA_ST_ERR_OFFSET)) {
                chunk_ok = true;
            } else if (status != OTA_ST_ERR_OFFSET) {
                ESP_LOGE(TAG, "chunk %u rejected, status %u next %lu",
                         seq, status, (unsigned long)next);
                goto out;
            }
        }
        if (!chunk_ok) {
            ESP_LOGE(TAG, "chunk %u: no ACK after retries", seq);
            goto out;
        }
        offset += want;
        seq++;
    }

    if (crc32 != cfg->image_crc32) {
        ESP_LOGE(TAG, "stream CRC32 mismatch, aborting before finish");
        send_abort_best_effort();
        goto out;
    }

    flen = build_frame(frame, OTA_MSG_FINISH, seq, 0U, NULL, 0U);
    for (unsigned attempt = 0; attempt < FRAME_RETRIES && !ok; attempt++) {
        if (!exchange(frame, flen, seq, 5000U, &status, &next)) {
            continue;
        }
        /* Повтор finish после потерянного ACK: приёмник уже DONE и
         * ответит ERR_STATE с next_offset == размер. Тоже успех. */
        if (next == cfg->image_size &&
            (status == OTA_ST_OK || status == OTA_ST_ERR_STATE)) {
            ok = true;
        } else {
            ESP_LOGE(TAG, "finish rejected, status %u", status);
            break;
        }
    }
    if (ok) {
        ESP_LOGI(TAG, "image staged pending on G474; reboot is G474 decision");
    }
out:
    esp_http_client_close(http);
    esp_http_client_cleanup(http);
    return ok;
}

static void wifi_event_handler(void *arg, esp_event_base_t base,
                               int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        if (s_wifi_retries < 5) {
            s_wifi_retries++;
            esp_wifi_connect();
        } else {
            xEventGroupSetBits(s_wifi_events, WIFI_FAIL_BIT);
        }
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        s_wifi_retries = 0;
        xEventGroupSetBits(s_wifi_events, WIFI_CONNECTED_BIT);
    }
}

static bool wifi_connect(const gw_config_t *cfg)
{
    s_wifi_events = xEventGroupCreate();
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t init_cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&init_cfg));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        WIFI_EVENT, ESP_EVENT_ANY_ID, wifi_event_handler, NULL, NULL));
    ESP_ERROR_CHECK(esp_event_handler_instance_register(
        IP_EVENT, IP_EVENT_STA_GOT_IP, wifi_event_handler, NULL, NULL));
    wifi_config_t wifi_cfg = {0};
    strncpy((char *)wifi_cfg.sta.ssid, cfg->ssid,
            sizeof(wifi_cfg.sta.ssid) - 1U);
    strncpy((char *)wifi_cfg.sta.password, cfg->pass,
            sizeof(wifi_cfg.sta.password) - 1U);
    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &wifi_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    EventBits_t bits = xEventGroupWaitBits(
        s_wifi_events, WIFI_CONNECTED_BIT | WIFI_FAIL_BIT, pdFALSE, pdFALSE,
        pdMS_TO_TICKS(30000));
    return (bits & WIFI_CONNECTED_BIT) != 0U;
}

static bool nvs_get_str_cfg(nvs_handle_t nvs, const char *key, char *out,
                        size_t cap)
{
    size_t len = cap;
    return nvs_get_str(nvs, key, out, &len) == ESP_OK && out[0] != '\0';
}

static bool load_config(gw_config_t *cfg)
{
    memset(cfg, 0, sizeof(*cfg));
    strncpy(cfg->ssid, CONFIG_OTA_GW_WIFI_SSID, sizeof(cfg->ssid) - 1U);
    strncpy(cfg->pass, CONFIG_OTA_GW_WIFI_PASS, sizeof(cfg->pass) - 1U);
    strncpy(cfg->url, CONFIG_OTA_GW_IMAGE_URL, sizeof(cfg->url) - 1U);
    cfg->image_size = (uint32_t)CONFIG_OTA_GW_IMAGE_SIZE;
    cfg->image_crc32 = (uint32_t)CONFIG_OTA_GW_IMAGE_CRC32;
    cfg->image_version = (uint32_t)CONFIG_OTA_GW_IMAGE_VERSION;

    nvs_handle_t nvs;
    if (nvs_open("ota_gw", NVS_READONLY, &nvs) == ESP_OK) {
        /* NVS перекрывает menuconfig: провижининг без пересборки. */
        (void)nvs_get_str_cfg(nvs, "ssid", cfg->ssid, sizeof(cfg->ssid));
        (void)nvs_get_str_cfg(nvs, "pass", cfg->pass, sizeof(cfg->pass));
        (void)nvs_get_str_cfg(nvs, "url", cfg->url, sizeof(cfg->url));
        (void)nvs_get_u32(nvs, "size", &cfg->image_size);
        (void)nvs_get_u32(nvs, "crc32", &cfg->image_crc32);
        (void)nvs_get_u32(nvs, "version", &cfg->image_version);
        nvs_close(nvs);
    }

    if (cfg->ssid[0] == '\0' || cfg->url[0] == '\0' ||
        cfg->image_size == 0U || cfg->image_size > SLOT_MAX_SIZE ||
        cfg->image_version == 0U) {
        ESP_LOGE(TAG, "config incomplete: set menuconfig or NVS ota_gw");
        return false;
    }
    if (strncmp(cfg->url, "https://", 8U) != 0) {
#if CONFIG_OTA_GW_ALLOW_HTTP
        ESP_LOGW(TAG, "plain HTTP allowed by config: bench only");
#else
        ESP_LOGE(TAG, "URL must be https:// (or enable bench HTTP)");
        return false;
#endif
    }
    return true;
}

static bool uart_setup(void)
{
    uart_config_t uart_cfg = {
        .baud_rate = CONFIG_OTA_GW_UART_BAUD,
        .data_bits = UART_DATA_8_BITS,
        .parity = UART_PARITY_DISABLE,
        .stop_bits = UART_STOP_BITS_1,
        .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,
        .source_clk = UART_SCLK_DEFAULT,
    };
    if (uart_driver_install(UART_NUM_1, 2048, 0, 0, NULL, 0) != ESP_OK ||
        uart_param_config(UART_NUM_1, &uart_cfg) != ESP_OK ||
        uart_set_pin(UART_NUM_1, CONFIG_OTA_GW_UART_TX_GPIO,
                     CONFIG_OTA_GW_UART_RX_GPIO, UART_PIN_NO_CHANGE,
                     UART_PIN_NO_CHANGE) != ESP_OK) {
        ESP_LOGE(TAG, "UART setup failed");
        return false;
    }
    return true;
}

void app_main(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES ||
        err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);

    gw_config_t cfg;
    if (!load_config(&cfg) || !uart_setup()) {
        ESP_LOGE(TAG, "gateway idle: fix config");
        return;
    }
    if (!wifi_connect(&cfg)) {
        ESP_LOGE(TAG, "Wi-Fi failed; G474 untouched");
        return;
    }

    /* Перезапуск сессии целиком идемпотентен: манифест стирает только
     * неактивный слот G474. Подтверждённый образ не трогается ни при
     * каком отказе шлюза. */
    bool done = false;
    for (unsigned attempt = 0; attempt < SESSION_ATTEMPTS && !done;
         attempt++) {
        if (attempt > 0U) {
            send_abort_best_effort();
            vTaskDelay(pdMS_TO_TICKS(1000));
        }
        done = run_session(&cfg);
    }
    ESP_LOGI(TAG, "%s", done ? "OTA session done"
                         : "OTA session failed, G474 keeps confirmed image");
}
