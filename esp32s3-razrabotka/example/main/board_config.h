#pragma once

/* Карта пинов учебного скелета без камеры.
 * Если подключается камера DVP, карта строится заново от схемы платы:
 * камера занимает около 16 линий. Не использовать без проверки:
 * strapping GPIO0/3/45/46, USB GPIO19/20, UART0 GPIO43/44,
 * flash/PSRAM GPIO26-32, на octal-PSRAM также GPIO33-37. */

#define BOARD_SERVO_PAN_GPIO   4
#define BOARD_SERVO_TILT_GPIO  5
#define BOARD_LIGHT_GPIO       6   /* LEDC, через драйвер LED, не напрямую */
#define BOARD_BUTTON_GPIO      7   /* кнопка на GND, внутренняя подтяжка вверх */
#define BOARD_I2C_SDA_GPIO     8
#define BOARD_I2C_SCL_GPIO     9
#define BOARD_BATT_ADC_GPIO    1   /* ADC1_CH0, делитель батареи, не выше 3.3 В */
#define BOARD_BATT_DIVIDER_X100 200 /* делитель 2:1, под свою схему */

/* Серво: импульсы по паспорту конкретного серво, значения учебные. */
#define SERVO_CENTER_US 1500
#define SERVO_MIN_US    1000
#define SERVO_MAX_US    2000
#define SERVO_PAN_LIMIT_DEG  40.0f
#define SERVO_TILT_LIMIT_DEG 25.0f

/* Кадр синтетического источника и порог тёмного пятна. */
#define FRAME_W 160
#define FRAME_H 120
#define VISION_DARK_THRESHOLD 90
#define VISION_MIN_AREA_PX    40
#define CAMERA_FOV_X_DEG 60.0f
#define CAMERA_FOV_Y_DEG 45.0f
