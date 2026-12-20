#include "telegram.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "esp_crt_bundle.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "sdkconfig.h"

static const char *TAG = "telegram";

bool telegram_enabled(void)
{
    return strlen(CONFIG_PERIMETR_TELEGRAM_TOKEN) > 0 &&
           strlen(CONFIG_PERIMETR_TELEGRAM_CHAT_ID) > 0;
}

static esp_err_t http_post(const char *url, const char *content_type,
                           const char *body, size_t body_len)
{
    const esp_http_client_config_t cfg = {
        .url = url,
        .method = HTTP_METHOD_POST,
        .timeout_ms = 20000,
        .crt_bundle_attach = esp_crt_bundle_attach,  /* проверяем сертификат */
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) {
        return ESP_ERR_NO_MEM;
    }
    esp_http_client_set_header(client, "Content-Type", content_type);
    esp_http_client_set_post_field(client, body, (int)body_len);
    esp_err_t err = esp_http_client_perform(client);
    if (err == ESP_OK &&
        esp_http_client_get_status_code(client) != 200) {
        ESP_LOGW(TAG, "Telegram ответил %d",
                 esp_http_client_get_status_code(client));
        err = ESP_FAIL;
    }
    esp_http_client_cleanup(client);
    return err;
}

esp_err_t telegram_send_text(const char *text)
{
    if (!telegram_enabled()) {
        return ESP_ERR_INVALID_STATE;
    }
    char url[192];
    snprintf(url, sizeof(url), "https://api.telegram.org/bot%s/sendMessage",
             CONFIG_PERIMETR_TELEGRAM_TOKEN);
    /* Текст наш собственный, без кавычек внутри: JSON собираем напрямую.
     * Если будешь подставлять чужие строки - нужна экранировка. */
    char body[512];
    snprintf(body, sizeof(body),
             "{\"chat_id\":\"%s\",\"text\":\"%s\"}",
             CONFIG_PERIMETR_TELEGRAM_CHAT_ID, text);
    return http_post(url, "application/json", body, strlen(body));
}

esp_err_t telegram_send_photo(const uint8_t *jpeg, size_t len,
                              const char *caption)
{
    if (!telegram_enabled()) {
        return ESP_ERR_INVALID_STATE;
    }
    char url[192];
    snprintf(url, sizeof(url), "https://api.telegram.org/bot%s/sendPhoto",
             CONFIG_PERIMETR_TELEGRAM_TOKEN);

    /* multipart/form-data собираем вручную: заголовок, JPEG, хвост.
     * Буфер в PSRAM/куче, освобождаем в любом случае. */
    const char *boundary = "perimetr-boundary-42";
    char head[512];
    int head_len = snprintf(
        head, sizeof(head),
        "--%s\r\nContent-Disposition: form-data; name=\"chat_id\"\r\n\r\n%s\r\n"
        "--%s\r\nContent-Disposition: form-data; name=\"caption\"\r\n\r\n%s\r\n"
        "--%s\r\nContent-Disposition: form-data; name=\"photo\"; "
        "filename=\"photo.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n",
        boundary, CONFIG_PERIMETR_TELEGRAM_CHAT_ID,
        boundary, caption, boundary);
    char tail[64];
    int tail_len = snprintf(tail, sizeof(tail), "\r\n--%s--\r\n", boundary);

    size_t total = head_len + len + tail_len;
    char *body = malloc(total);
    if (body == NULL) {
        return ESP_ERR_NO_MEM;
    }
    memcpy(body, head, head_len);
    memcpy(body + head_len, jpeg, len);
    memcpy(body + head_len + len, tail, tail_len);

    char content_type[96];
    snprintf(content_type, sizeof(content_type),
             "multipart/form-data; boundary=%s", boundary);
    esp_err_t err = http_post(url, content_type, body, total);
    free(body);
    return err;
}

/* --- Опрос команд: учебный разбор JSON без библиотеки ---
 * Идём по обновлениям ("update_id":N), в каждом ищем отправителя
 * ("chat":{"id":N - в JSON Telegram это число, не строка) и команду
 * ("text":"/команда"). Команду принимаем ТОЛЬКО от настроенного
 * PERIMETR_TELEGRAM_CHAT_ID: иначе любой, кто напишет боту /vorota,
 * откроет ворота. Чужие команды молча пропускаем (не отвечаем, чтобы
 * не подтверждать чужому, что бот живой), но offset всё равно двигаем
 * за них - иначе одна чужая команда зациклит опрос навсегда.
 * Для боевого бота лучше cJSON, но здесь важно показать механизм,
 * а не тащить парсер ради пяти команд. */
static int64_t s_update_offset;

typedef struct {
    char *buf;
    size_t len;
    size_t cap;
} http_buf_t;

static esp_err_t collect_event(esp_http_client_event_t *event)
{
    if (event->event_id == HTTP_EVENT_ON_DATA && event->data_len > 0) {
        http_buf_t *b = (http_buf_t *)event->user_data;
        if (b->len + event->data_len + 1 > b->cap) {
            size_t new_cap = (b->len + event->data_len + 1) * 2;
            char *grown = realloc(b->buf, new_cap);
            if (grown == NULL) {
                return ESP_ERR_NO_MEM;
            }
            b->buf = grown;
            b->cap = new_cap;
        }
        memcpy(b->buf + b->len, event->data, event->data_len);
        b->len += event->data_len;
        b->buf[b->len] = '\0';
    }
    return ESP_OK;
}

esp_err_t telegram_poll_command(char *cmd_out, size_t cmd_out_len)
{
    if (!telegram_enabled()) {
        return ESP_ERR_INVALID_STATE;
    }
    char url[256];
    snprintf(url, sizeof(url),
             "https://api.telegram.org/bot%s/getUpdates?offset=%lld&timeout=0",
             CONFIG_PERIMETR_TELEGRAM_TOKEN, (long long)s_update_offset);

    http_buf_t body = {0};
    const esp_http_client_config_t cfg = {
        .url = url,
        .timeout_ms = 10000,
        .crt_bundle_attach = esp_crt_bundle_attach,
        .event_handler = collect_event,
        .user_data = &body,
    };
    esp_http_client_handle_t client = esp_http_client_init(&cfg);
    if (client == NULL) {
        return ESP_ERR_NO_MEM;
    }
    esp_err_t err = esp_http_client_perform(client);
    esp_http_client_cleanup(client);
    if (err != ESP_OK || body.buf == NULL) {
        free(body.buf);
        return err != ESP_OK ? err : ESP_ERR_NOT_FOUND;
    }

    /* Настроенный chat_id в menuconfig - строка, в ответе Telegram -
     * число: приводим настройку к числу один раз и сравниваем числа.
     * Нечисловая настройка даст 0, с настоящим chat_id он не совпадёт -
     * команды просто не будут приниматься (закрыто, а не открыто). */
    const long long own_chat_id =
        strtoll(CONFIG_PERIMETR_TELEGRAM_CHAT_ID, NULL, 10);

    err = ESP_ERR_NOT_FOUND;
    const char *p = body.buf;
    while ((p = strstr(p, "\"update_id\":")) != NULL) {
        /* Двигаем offset за каждое обновление, своё и чужое, чтобы
         * не читать одно и то же и не зациклиться на чужой команде. */
        long long id = strtoll(p + 12, NULL, 10);
        if (id + 1 > s_update_offset) {
            s_update_offset = id + 1;
        }
        /* Граница этого обновления - следующее "update_id" или конец
         * ответа: chat и text ищем только внутри, иначе команда
         * склеится с отправителем соседнего обновления. */
        const char *next = strstr(p + 12, "\"update_id\":");
        const char *limit = next != NULL ? next : body.buf + body.len;

        const char *chat = strstr(p, "\"chat\":{\"id\":");
        const char *text = strstr(p, "\"text\":\"/");
        if (chat != NULL && chat < limit && text != NULL && text < limit &&
            strtoll(chat + 13, NULL, 10) == own_chat_id &&
            err != ESP_OK) {
            /* Своя команда: берём первую, остальные в этой выдаче
             * пропадут вместе с offset - как и раньше, опрос частый. */
            text += 8;  /* начало "/команда" */
            const char *end = strchr(text, '"');
            if (end != NULL && end < limit &&
                (size_t)(end - text) < cmd_out_len) {
                memcpy(cmd_out, text, end - text);
                cmd_out[end - text] = '\0';
                err = ESP_OK;
            }
        }
        /* Чужая команда: ничего не делаем и не отвечаем. */
        p += 12;
    }
    free(body.buf);
    return err;
}
