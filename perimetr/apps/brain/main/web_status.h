#pragma once

#include <stdbool.h>
#include "esp_err.h"

/*
 * Локальная веб-страница статуса. Только чтение, без управления:
 * в исходном примере любой в локальной сети мог открыть ворота,
 * выключить сирену и увидеть пароль Wi-Fi и токен бота в HTML.
 * Здесь паролей на странице нет, а управление - панелью и ботом.
 */

typedef struct {
    bool guard_on;
    bool siren_allowed;
    bool wifi_connected;
    int node_count;
} web_status_t;

esp_err_t web_status_start(void);
void web_status_update(const web_status_t *status);
