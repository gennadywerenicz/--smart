#include "web_status.h"

#include <stdio.h>
#include <string.h>

#include "esp_http_server.h"
#include "registry.h"

static web_status_t s_status;

void web_status_update(const web_status_t *status)
{
    s_status = *status;
}

static esp_err_t root_handler(httpd_req_t *req)
{
    char page[2048];
    int pos = snprintf(page, sizeof(page),
        "<!doctype html><html><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>ПЕРИМЕТР</title></head><body>"
        "<h1>ПЕРИМЕТР</h1>"
        "<p>Охрана: <b>%s</b></p>"
        "<p>Сирена разрешена: <b>%s</b></p>"
        "<p>Интернет: <b>%s</b></p>"
        "<h2>Блоки</h2>",
        s_status.guard_on ? "ВКЛЮЧЕНА" : "выключена",
        s_status.siren_allowed ? "да" : "нет",
        s_status.wifi_connected ? "есть" : "нет, работаем локально");

    for (int i = 0; i < registry_count() && pos < (int)sizeof(page) - 160; i++) {
        brain_node_t *node = registry_get(i);
        pos += snprintf(page + pos, sizeof(page) - pos,
                        "<p>%s %u: входы 0x%02X, выходы 0x%02X, батарея %u мВ</p>",
                        perimetr_device_type_name(node->device_type), node->id,
                        node->inputs, node->outputs, node->battery_mv);
    }
    snprintf(page + pos, sizeof(page) - pos, "</body></html>");

    httpd_resp_set_type(req, "text/html; charset=utf-8");
    return httpd_resp_send(req, page, HTTPD_RESP_USE_STRLEN);
}

esp_err_t web_status_start(void)
{
    httpd_config_t cfg = HTTPD_DEFAULT_CONFIG();
    httpd_handle_t server = NULL;
    esp_err_t err = httpd_start(&server, &cfg);
    if (err != ESP_OK) {
        return err;
    }
    const httpd_uri_t root = {
        .uri = "/",
        .method = HTTP_GET,
        .handler = root_handler,
        .user_ctx = NULL,
    };
    return httpd_register_uri_handler(server, &root);
}
