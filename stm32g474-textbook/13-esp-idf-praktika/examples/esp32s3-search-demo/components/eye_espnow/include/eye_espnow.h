#pragma once
#include <stdint.h>
#include "esp_err.h"

esp_err_t eye_espnow_init(uint8_t channel, const uint8_t peer_mac[6]);
esp_err_t eye_espnow_send_motion(void);
