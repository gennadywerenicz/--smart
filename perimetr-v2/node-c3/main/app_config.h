/* Пины узла: смени под свою плату. */
#pragma once

#define NODE_ID 1
#define NODE_CHANNEL 1
/* MAC шлюза у базы: вписать после прошивки шлюза. */
#define GATEWAY_MAC {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF}
#define PIR_GPIO 4     /* датчик движения */
#define REED_GPIO 5    /* геркон открытия, замыкание на землю */
#define DEBOUNCE_MS 50
#define HEARTBEAT_MS 60000
