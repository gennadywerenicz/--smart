#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

/* Следящая камера без ИИ: Nucleo-G474RE + OV7670 с FIFO AL422B + 2 серво.
 *
 * Пины (проверить по схеме конкретного модуля камеры, модули различаются):
 *   PA0  TIM2_CH1 AF1  серво pan (горизонталь)
 *   PA1  TIM2_CH2 AF1  серво tilt (вертикаль)
 *   PA2/PA3 USART2 AF7 лог в ST-LINK VCP (115200)
 *   PA5  светодиод статуса Nucleo
 *   PA8  TIM1_CH1 AF6  XCLK камеры (если у модуля нет своего генератора)
 *   PA9  выход         RCLK FIFO
 *   PA10 выход         RRST FIFO
 *   PB0  выход         WRST FIFO
 *   PB1  выход         WEN FIFO
 *   PB2  выход         OE FIFO
 *   PB3  вход          VSYNC камеры
 *   PB6/PB7 open-drain SCCB (программный I2C): SIOC/SIOD
 *   PC0..PC7 входы     D0..D7 FIFO
 * PB8 не используем: на Nucleo-G474RE это BOOT0.
 * Питание серво - отдельный BEC 5 В, не от Nucleo. Земли общие.
 * Камера 3,3 В. 5 В на входы камеры нельзя без проверки схемы модуля. */

/* Кадр: 160x120 RGB565 = 38400 байт. Больше в RAM G474 честно не влезает
 * вместе с программой (96 КБ обычной RAM, CCM обычному DMA недоступна). */
#define CAM_W 160
#define CAM_H 120

/* 1 - G474 даёт XCLK на PA8; 0 - у модуля свой генератор, PA8 не трогаем. */
#define CAMERA_XCLK_FROM_G474 1
/* Частота XCLK из datasheet модуля. 12 МГц - пример, не догма. */
#define CAMERA_XCLK_HZ 12000000u

/* SCCB: 7-битный адрес OV7670. Проверить по datasheet модуля. */
#define CAMERA_SCCB_ADDR 0x21u

/* Полярности сигналов FIFO. У модулей разных продавцов встречаются
 * инверсии: сверять со схемой и datasheet AL422B, менять здесь. */
#define FIFO_WEN_ACTIVE_HIGH 1
#define FIFO_OE_ACTIVE_LOW   1
#define FIFO_VSYNC_ACTIVE_HIGH 1

/* Серво: углы от центра, миллиградусы. Лимиты механики, не серво. */
#define PAN_MIN_MDEG   (-70000)
#define PAN_MAX_MDEG   ( 70000)
#define TILT_MIN_MDEG  (-40000)
#define TILT_MAX_MDEG  ( 40000)
/* Знаки монтажа: если камера уезжает от цели, перевернуть знак оси. */
#define PAN_SIGN  ( 1)
#define TILT_SIGN ( 1)

/* Калибровка импульсов под конкретное серво, проверять на стенде.
 * MG90S: центр около 1500 мкс, ход ограничен SERVO_MIN/MAX_US. */
#define SERVO_CENTER_US       1500
#define SERVO_US_PER_DEG_X100 1111  /* 11,11 мкс/град: 500..2500 мкс / 180 град */
#define SERVO_MIN_US          700
#define SERVO_MAX_US          2300
#define SLEW_MDEG_PER_SEC     180000 /* предел скорости доворота головы */

/* Оптика: горизонтальный угол зрения объектива, градусы. Измерить по
 * факту (две метки на известной дистанции), не верить надписи продавца. */
#define CAMERA_FOV_X_DEG 55.0f

/* Контур: Калман по центроиду + P-регулятор. Интеграла нет сознательно:
 * постоянный перекос лечится калибровкой центра, а интеграл при потере
 * цели только накапливает ветер. */
#define CONTROL_KP        0.55f  /* доля ошибки пеленга за кадр */
#define CONTROL_DEADBAND_PX 1.5f
#define CONTROL_MAX_STEP_MDEG 12000 /* не больше 12 град за один кадр */
#define CONTROL_PREDICT_MS 60    /* предсказание Калмана на задержку контура */

/* Потеря цели: держать позицию LOST_HOLD_MS, потом плавно в центр.
 * Поисковый свип выключен по умолчанию: голова, которая сама ищет,
 * на стенде выглядит живой, а в работе уводит камеру от сцены. */
#define LOST_HOLD_MS 1000u
#define SEARCH_SWEEP 0

#define UART_BAUD 115200u
#define SYSCLK_HZ 170000000u /* HSI16 -> PLL, см. clock_init в main.c */

#endif
