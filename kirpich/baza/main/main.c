/* База ESP32-S3: ESP-NOW от кирпичей, Wi-Fi, Telegram по HTTPS.
 * Идея: Геннадий Веренич · Реализация: Muse.
 * Прототип без отдельного сервера: бот живёт на базе, база онлайн.
 * Привязка по кнопке и одноразовому коду, не по постоянному коду. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "config.h"
#include "kirpich_logic.h"
#include "driver/gpio.h"
#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_now.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "nvs.h"
#include "nvs_flash.h"

static const char *TAG = "baza";
static QueueHandle_t s_rx_queue;
static int64_t s_chat_id;              /* привязанный пользователь, 0 = нет */
static uint32_t s_bind_code;           /* одноразовый код, 0 = привязка закрыта */
static uint32_t s_bind_expires;        /* срок жизни кода, секунды аптайма */

typedef struct {
    bool seen;
    culture_t culture;
    measurement_t last;
    alert_state_t alerts;
} brick_state_t;
static brick_state_t s_bricks[MAX_BRICKS];

static uint32_t now_s(void) { return (uint32_t)(esp_timer_get_time() / 1000000); }

static void on_recv(const esp_now_recv_info_t *info, const uint8_t *data, int len)
{
    if (len != sizeof(measurement_t)) return;
    measurement_t m;
    memcpy(&m, data, sizeof(m));
    xQueueSend(s_rx_queue, &m, 0);
}

/* --- Telegram --- */
static void telegram_send(const char *text)
{
    if (!s_chat_id) return;
    char url[160];
    snprintf(url, sizeof(url),
             "https://api.telegram.org/bot%s/sendMessage", TELEGRAM_TOKEN);
    char body[768];
    /* Текст наш, кавычек и обратных слэшей в нём нет по построению. */
    snprintf(body, sizeof(body),
             "{\"chat_id\":%lld,\"text\":\"%s\"}", (long long)s_chat_id, text);
    esp_http_client_config_t cfg = { .url = url, .method = HTTP_METHOD_POST,
        .crt_bundle_attach = esp_crt_bundle_attach, .timeout_ms = 10000 };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    esp_http_client_set_header(c, "Content-Type", "application/json");
    esp_http_client_set_post_field(c, body, strlen(body));
    esp_http_client_perform(c);
    esp_http_client_cleanup(c);
}

static const char *alert_text(alert_kind_t kind)
{
    switch (kind) {
    case ALERT_FROST: return "Заморозок! Укрой теплицу.";
    case ALERT_HEAT: return "Перегрев! Открой форточку.";
    case ALERT_DRY: return "Сухо, полей сегодня.";
    case ALERT_OVERWATER: return "Перелив давно, корни гниют. Не поливай, проветри.";
    case ALERT_PH_LOW: return "Почва кислее нормы.";
    case ALERT_PH_HIGH: return "Почва щелочнее нормы.";
    case ALERT_MOIST_LOW: return "Влажность ниже нормы, последи.";
    case ALERT_MOIST_HIGH: return "Влажность выше нормы, последи.";
    case ALERT_TEMP_LOW: return "Холодновато для культуры.";
    case ALERT_TEMP_HIGH: return "Жарковато для культуры.";
    case ALERT_DEW_RISK: return "Ночью роса, риск грибка. Проветри.";
    default: return "";
    }
}

static void handle_measurement(const measurement_t *m)
{
    if (m->brick_id >= MAX_BRICKS || !measurement_plausible(m)) return;
    brick_state_t *b = &s_bricks[m->brick_id];
    b->seen = true;
    b->last = *m;
    uint32_t hold = 0;
    if ((m->valid_mask & MEAS_VALID_MOISTURE) && m->soil_moist_pct > 90.0f) {
        if (!b->alerts.overwater_since) b->alerts.overwater_since = now_s();
        hold = now_s() - b->alerts.overwater_since;
    } else {
        b->alerts.overwater_since = 0;
    }
    alert_t a = evaluate_measurement(b->culture, m, hold);
    if (alert_should_send(&b->alerts, &a, now_s())) {
        char text[448];
        char moist[64], soil[64], air[64];
        if (m->valid_mask & MEAS_VALID_MOISTURE)
            snprintf(moist, sizeof(moist), "влажность %.0f%%", m->soil_moist_pct);
        else snprintf(moist, sizeof(moist), "влажность: нет датчика");
        if (m->valid_mask & MEAS_VALID_SOIL_TEMP)
            snprintf(soil, sizeof(soil), "почва %.1f C", m->soil_temp_c);
        else snprintf(soil, sizeof(soil), "почва: нет датчика");
        if (m->valid_mask & MEAS_VALID_AIR)
            snprintf(air, sizeof(air), "воздух %.1f C", m->air_temp_c);
        else snprintf(air, sizeof(air), "воздух: нет датчика");
        snprintf(text, sizeof(text), "%s, кирпич %d: %s, %s, %s. %s",
                 CULTURE_NORMS[b->culture].name_ru, m->brick_id,
                 moist, soil, air, alert_text(a.kind));
        telegram_send(text);
    }
}

/* Команды бота: /bind КОД, /status, /brick НОМЕР cucumber|strawberry,
 * /ph НОМЕР ЗНАЧЕНИЕ — приём замера pH-врача (сам врач второй этап),
 * /cal4 СЫРОЕ и /cal7 СЫРОЕ — калибровка врача в две точки. */
static ph_cal_t s_ph_cal;

/* --- Состояние базы в NVS: переживает перезагрузку ---
 * Сохраняем только то, что задаёт человек и что не протухает:
 * привязанный chat, культуры кирпичей и калибровку pH. Последние
 * измерения и антиспам НЕ сохраняем: антиспам считается от аптайма,
 * после перезагрузки его времена бессмысленны, а старое измерение
 * в /status выдавало бы себя за свежее. Кирпичи сами появятся по
 * первому измерению, культура подхватится из NVS.
 * Пишем в момент изменения (привязка, /brick, /cal4, /cal7), а не
 * периодически: флеш не изнашивается, а свет могут выключить в
 * любой момент. */
#define STATE_NVS_NAMESPACE "kirpich"

static void state_save(void)
{
    nvs_handle_t h;
    if (nvs_open(STATE_NVS_NAMESPACE, NVS_READWRITE, &h) != ESP_OK) {
        ESP_LOGW(TAG, "NVS не открылась, состояние не сохранено");
        return;
    }
    uint8_t cultures[MAX_BRICKS];
    for (int i = 0; i < MAX_BRICKS; i++)
        cultures[i] = (uint8_t)s_bricks[i].culture;
    esp_err_t err = nvs_set_i64(h, "chat_id", s_chat_id);
    if (err == ESP_OK)
        err = nvs_set_blob(h, "ph_cal", &s_ph_cal, sizeof(s_ph_cal));
    if (err == ESP_OK)
        err = nvs_set_blob(h, "cultures", cultures, sizeof(cultures));
    if (err == ESP_OK)
        err = nvs_commit(h);
    if (err != ESP_OK)
        ESP_LOGW(TAG, "Состояние в NVS не записалось: %s",
                 esp_err_to_name(err));
    nvs_close(h);
}

static void state_load(void)
{
    nvs_handle_t h;
    if (nvs_open(STATE_NVS_NAMESPACE, NVS_READONLY, &h) != ESP_OK)
        return; /* первый запуск: сохранять ещё нечего было */
    int64_t chat = 0;
    if (nvs_get_i64(h, "chat_id", &chat) == ESP_OK)
        s_chat_id = chat;
    ph_cal_t cal;
    size_t len = sizeof(cal);
    if (nvs_get_blob(h, "ph_cal", &cal, &len) == ESP_OK &&
        len == sizeof(cal)) {
        s_ph_cal = cal;
        /* valid пересчитываем, а не верим записи: равные сырые точки
         * дали бы деление на ноль в ph_from_raw. */
        s_ph_cal.valid = s_ph_cal.raw_at_ph401 != 0 &&
                         s_ph_cal.raw_at_ph700 != 0 &&
                         s_ph_cal.raw_at_ph401 != s_ph_cal.raw_at_ph700;
    }
    uint8_t cultures[MAX_BRICKS];
    len = sizeof(cultures);
    if (nvs_get_blob(h, "cultures", cultures, &len) == ESP_OK &&
        len == sizeof(cultures)) {
        for (int i = 0; i < MAX_BRICKS; i++)
            s_bricks[i].culture = cultures[i] < CULTURE_COUNT
                                      ? (culture_t)cultures[i]
                                      : CULTURE_CUCUMBER;
    }
    nvs_close(h);
    if (s_chat_id)
        ESP_LOGI(TAG, "Состояние из NVS: привязка и настройки на месте");
}

static void handle_command(int64_t chat, const char *text)
{
    if (strncmp(text, "/bind ", 6) == 0) {
        uint32_t code = strtoul(text + 6, NULL, 10);
        if (s_bind_code && code == s_bind_code && now_s() < s_bind_expires) {
            s_chat_id = chat;
            s_bind_code = 0;
            state_save(); /* привязка переживёт перезагрузку */
            telegram_send("База привязана. Кирпичи появятся сами.");
        }
        return;
    }
    if (chat != s_chat_id) return; /* чужим не отвечаем */
    if (strcmp(text, "/status") == 0) {
        char buf[1024] = "";
        for (int i = 0; i < MAX_BRICKS; i++) {
            if (!s_bricks[i].seen) continue;
            char line[224];
            const measurement_t *l = &s_bricks[i].last;
            char moist[64], soil[64], batt[64];
            if (l->valid_mask & MEAS_VALID_MOISTURE)
                snprintf(moist, sizeof(moist), "влажность %.0f%%", l->soil_moist_pct);
            else snprintf(moist, sizeof(moist), "влажность: нет датчика");
            if (l->valid_mask & MEAS_VALID_SOIL_TEMP)
                snprintf(soil, sizeof(soil), "почва %.1f C", l->soil_temp_c);
            else snprintf(soil, sizeof(soil), "почва: нет датчика");
            if (l->valid_mask & MEAS_VALID_BATTERY)
                snprintf(batt, sizeof(batt), "батарея %.2f В", l->battery_v);
            else snprintf(batt, sizeof(batt), "батарея: нет датчика");
            snprintf(line, sizeof(line), "%s, кирпич %d: %s, %s, %s\n",
                     CULTURE_NORMS[s_bricks[i].culture].name_ru, i,
                     moist, soil, batt);
            strncat(buf, line, sizeof(buf) - strlen(buf) - 1);
        }
        telegram_send(buf[0] ? buf : "Кирпичей пока не слышно.");
    } else if (strncmp(text, "/brick ", 7) == 0) {
        int id; char name[32];
        if (sscanf(text + 7, "%d %31s", &id, name) == 2 &&
            id >= 0 && id < MAX_BRICKS) {
            s_bricks[id].culture =
                strcmp(name, "strawberry") == 0 ? CULTURE_STRAWBERRY
                                                : CULTURE_CUCUMBER;
            state_save();
            telegram_send("Культура кирпича изменена.");
        }
    } else if (strncmp(text, "/ph ", 4) == 0) {
        int id; float ph;
        if (sscanf(text + 4, "%d %f", &id, &ph) == 2 &&
            id >= 0 && id < MAX_BRICKS && s_bricks[id].seen) {
            measurement_t m = s_bricks[id].last;
            m.ph_valid = true; m.ph = ph;
            handle_measurement(&m);
            telegram_send("Замер pH принят.");
        }
    } else if (strncmp(text, "/cal4 ", 6) == 0) {
        s_ph_cal.raw_at_ph401 = strtof(text + 6, NULL);
        s_ph_cal.valid = s_ph_cal.raw_at_ph700 != 0 &&
                         s_ph_cal.raw_at_ph700 != s_ph_cal.raw_at_ph401;
        state_save();
        telegram_send("Точка pH 4.01 записана.");
    } else if (strncmp(text, "/cal7 ", 6) == 0) {
        s_ph_cal.raw_at_ph700 = strtof(text + 6, NULL);
        s_ph_cal.cal_temp_c = 25.0f;
        s_ph_cal.valid = s_ph_cal.raw_at_ph401 != 0 &&
                         s_ph_cal.raw_at_ph401 != s_ph_cal.raw_at_ph700;
        state_save();
        telegram_send("Точка pH 7.00 записана.");
    }
}

/* Опрос getUpdates, разбор минимальный: ищем chat id и text.
 * Для прототипа хватает, полноценный JSON-парсер позже. */
static int64_t s_update_offset;
static void telegram_poll(void)
{
    char url[256];
    snprintf(url, sizeof(url),
             "https://api.telegram.org/bot%s/getUpdates?timeout=0&offset=%lld",
             TELEGRAM_TOKEN, (long long)s_update_offset);
    esp_http_client_config_t cfg = { .url = url,
        .crt_bundle_attach = esp_crt_bundle_attach, .timeout_ms = 10000 };
    esp_http_client_handle_t c = esp_http_client_init(&cfg);
    if (esp_http_client_open(c, 0) != ESP_OK) { esp_http_client_cleanup(c); return; }
    static char buf[4096];
    int n = esp_http_client_read(c, buf, sizeof(buf) - 1);
    esp_http_client_cleanup(c);
    if (n <= 0) return;
    buf[n] = 0;
    char *p = buf;
    while ((p = strstr(p, "\"update_id\":")) != NULL) {
        s_update_offset = strtoll(p + 12, NULL, 10) + 1;
        char *chat = strstr(p, "\"chat\":{\"id\":");
        char *txt = strstr(p, "\"text\":\"");
        if (chat && txt) {
            int64_t chat_id = strtoll(chat + 13, NULL, 10);
            char text[128];
            size_t i = 0;
            for (char *q = txt + 8; *q && *q != '"' && i < sizeof(text) - 1; q++)
                text[i++] = *q;
            text[i] = 0;
            handle_command(chat_id, text);
        }
        p += 12;
    }
}

static void wifi_start(void)
{
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t wc = WIFI_INIT_CONFIG_DEFAULT();
    esp_wifi_init(&wc);
    wifi_config_t cfg = {0};
    strncpy((char *)cfg.sta.ssid, WIFI_SSID, sizeof(cfg.sta.ssid));
    strncpy((char *)cfg.sta.password, WIFI_PASS, sizeof(cfg.sta.password));
    esp_wifi_set_mode(WIFI_MODE_STA);
    esp_wifi_set_config(WIFI_IF_STA, &cfg);
    esp_wifi_start();
    esp_wifi_connect();
}

void app_main(void)
{
    /* NVS: если раздел переполнен или от другой версии IDF -
     * стереть и инициализировать заново (стандартный приём IDF),
     * иначе состояние молча не будет сохраняться. */
    esp_err_t nvs_err = nvs_flash_init();
    if (nvs_err == ESP_ERR_NVS_NO_FREE_PAGES ||
        nvs_err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        nvs_flash_erase();
        nvs_flash_init();
    }
    state_load(); /* привязка, культуры, калибровка pH с прошлого раза */
    esp_netif_init();
    esp_event_loop_create_default();
    wifi_start();
    esp_now_init();
    esp_now_register_recv_cb(on_recv);
    /* Broadcast-пир для маяка: кирпичи находят канал и MAC базы сами,
     * роутер вручную настраивать не надо. */
    static const uint8_t broadcast_mac[6] =
        {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
    esp_now_peer_info_t bpeer = { .channel = 0, .encrypt = false };
    memcpy(bpeer.peer_addr, broadcast_mac, 6);
    esp_now_add_peer(&bpeer);
    uint8_t mac[6];
    esp_wifi_get_mac(WIFI_IF_STA, mac);
    ESP_LOGI(TAG, "MAC базы %02x:%02x:%02x:%02x:%02x:%02x, кирпичи найдут её по маяку",
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);

    gpio_config_t btn = { .pin_bit_mask = 1ULL << PIN_BIND_BUTTON,
                          .mode = GPIO_MODE_INPUT,
                          .pull_up_en = GPIO_PULLUP_ENABLE };
    gpio_config(&btn);

    s_rx_queue = xQueueCreate(16, sizeof(measurement_t));
    measurement_t m;
    uint32_t last_poll = 0;
    int64_t last_beacon_us = 0;
    while (1) {
        /* Маяк каждые 400 мс на канале роутера. */
        if (esp_timer_get_time() - last_beacon_us >= 400000) {
            last_beacon_us = esp_timer_get_time();
            uint8_t ch = 0;
            wifi_second_chan_t second;
            esp_wifi_get_channel(&ch, &second);
            baza_beacon_t beacon = { .magic = BAZA_BEACON_MAGIC, .channel = ch };
            esp_now_send(broadcast_mac, (const uint8_t *)&beacon, sizeof(beacon));
        }
        if (xQueueReceive(s_rx_queue, &m, pdMS_TO_TICKS(200)) == pdTRUE)
            handle_measurement(&m);
        /* Кнопка привязки: одноразовый код на 5 минут в лог базы.
         * Пользователь читает его с наклейки/экрана при установке. */
        if (gpio_get_level(PIN_BIND_BUTTON) == 0 && !s_bind_code) {
            s_bind_code = 100000 + esp_random() % 900000;
            s_bind_expires = now_s() + 300;
            ESP_LOGI(TAG, "Код привязки: %lu, действует 5 минут",
                     (unsigned long)s_bind_code);
        }
        if (now_s() - last_poll >= 5) {
            last_poll = now_s();
            telegram_poll();
        }
    }
}
