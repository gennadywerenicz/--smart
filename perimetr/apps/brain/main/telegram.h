#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

/*
 * Telegram-бот Мозга. Работает только если есть интернет и заданы
 * токен и chat ID в menuconfig. Охрана от Telegram НЕ зависит:
 * нет интернета - сирена и панель работают, фото ждёт в FAT-хранилище.
 *
 * Команды бота специально ограничены: /status, /vorota, /nasos_on,
 * /nasos_off, /svet_on, /svet_off. Охрану бот включить/выключить НЕ может:
 * тумблер на панели главнее, как в ТЗ.
 */

bool telegram_enabled(void);
esp_err_t telegram_send_text(const char *text);
esp_err_t telegram_send_photo(const uint8_t *jpeg, size_t len,
                              const char *caption);

/* Опросить бота один раз. Возвращает строку команды вида "/status"
 * в буфер cmd_out или ESP_ERR_NOT_FOUND, если команд нет. */
esp_err_t telegram_poll_command(char *cmd_out, size_t cmd_out_len);
