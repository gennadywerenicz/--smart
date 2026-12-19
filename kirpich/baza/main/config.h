/* Все настройки базы в одном месте.
 * Секреты (Wi-Fi, токен Telegram) лежат в config_local.h рядом,
 * этот файл в гит не попадает (.gitignore). Скопировать
 * config_local.example.h в config_local.h и вписать свои значения. */
#pragma once

#if __has_include("config_local.h")
#include "config_local.h"
#endif
#ifndef WIFI_SSID
#define WIFI_SSID       "CHANGE_ME"
#endif
#ifndef WIFI_PASS
#define WIFI_PASS       "CHANGE_ME"
#endif
#ifndef TELEGRAM_TOKEN
#define TELEGRAM_TOKEN  "CHANGE_ME"  /* токен бота от BotFather */
#endif

#define PIN_BIND_BUTTON 0            /* кнопка привязки, GPIO0 */
/* Канал ESP-NOW база не задаёт: живёт на канале роутера и шлёт
 * маяк, кирпичи находят канал и MAC базы сами. */
#define MAX_BRICKS      20
