/* Все настройки базы в одном месте. Секреты вписать перед прошивкой,
 * в публичный репозиторий с токеном не заливать. */
#pragma once

#define WIFI_SSID       "CHANGE_ME"
#define WIFI_PASS       "CHANGE_ME"
#define TELEGRAM_TOKEN  "CHANGE_ME"  /* токен бота от BotFather */

#define PIN_BIND_BUTTON 0            /* кнопка привязки, GPIO0 */
#define ESPNOW_CHANNEL  1            /* тот же канал, что у роутера и кирпичей */
#define MAX_BRICKS      20
