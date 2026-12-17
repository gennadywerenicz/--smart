#pragma once

/*
 * Глаз: ESP32-S3 с PSRAM + камера OV2640/OV5640.
 *
 * Фотоловушка как отдельное устройство убрана: чужая ловушка физически
 * не может писать в PSRAM нашего S3. Поэтому камера своя, и JPEG
 * ложится напрямую в frame buffer в PSRAM. Никакой SD-карты,
 * никакого переключения шины и кражи файлов у чужой прошивки.
 *
 * Пины камеры - распространённая разводка плат ESP32-S3-CAM
 * (Freenove и клоны). Под свою плату сверься со схемой и поправь здесь.
 *
 * Пины пробуждения обязаны быть RTC GPIO (0..21 на S3).
 * PIR и тампер оба активны высоким уровнем: ext1 умеет будить
 * по нескольким пинам только в одной полярности.
 */
#define EYE_PIR_GPIO        GPIO_NUM_1
#define EYE_TAMPER_GPIO     GPIO_NUM_2
#define EYE_BIND_GPIO       GPIO_NUM_21
#define EYE_LED_GPIO        GPIO_NUM_47
#define EYE_IR_LED_GPIO     GPIO_NUM_48  /* ИК-подсветка через MOSFET, если есть */

/* Камера: параллельный DVP-интерфейс + SCCB (I2C-подобная шина сенсора). */
#define EYE_CAM_XCLK_GPIO   GPIO_NUM_15
#define EYE_CAM_SIOD_GPIO   GPIO_NUM_4
#define EYE_CAM_SIOC_GPIO   GPIO_NUM_5
#define EYE_CAM_Y9_GPIO     GPIO_NUM_16
#define EYE_CAM_Y8_GPIO     GPIO_NUM_17
#define EYE_CAM_Y7_GPIO     GPIO_NUM_18
#define EYE_CAM_Y6_GPIO     GPIO_NUM_12
#define EYE_CAM_Y5_GPIO     GPIO_NUM_10
#define EYE_CAM_Y4_GPIO     GPIO_NUM_8
#define EYE_CAM_Y3_GPIO     GPIO_NUM_9
#define EYE_CAM_Y2_GPIO     GPIO_NUM_11
#define EYE_CAM_VSYNC_GPIO  GPIO_NUM_6
#define EYE_CAM_HREF_GPIO   GPIO_NUM_7
#define EYE_CAM_PCLK_GPIO   GPIO_NUM_13
#define EYE_CAM_PWDN_GPIO   GPIO_NUM_NC
#define EYE_CAM_RESET_GPIO  GPIO_NUM_NC

#define EYE_BATTERY_ADC_CHANNEL ADC_CHANNEL_2  /* GPIO3, делитель 1:2 */

#define EYE_HEARTBEAT_S        (6 * 3600)
#define EYE_PHOTO_WINDOW       16    /* кусков между ожиданиями NACK */
#define EYE_PHOTO_MAX_ROUNDS   3
#define EYE_CAMERA_WARMUP_FRAMES 3   /* первые кадры после старта - мусор по экспозиции */
