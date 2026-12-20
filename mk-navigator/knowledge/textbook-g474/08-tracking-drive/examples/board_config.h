#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

/* Пины Nucleo-G474RE:
 * PA0 TIM2_CH1 (AF1) серво X, PA1 TIM2_CH2 (AF1) серво Y
 * PA2 USART2_TX (AF7), PA3 USART2_RX (AF7) связь с верхним уровнем
 * PA5 светодиод статуса, PA6 вспомогательный выход разрешения
 * (например через MOSFET), по умолчанию выключен
 * Питание серво - отдельный BEC, не от Nucleo. Земли общие.
 * PA2/PA3 на Nucleo связаны со ST-LINK VCP: для внешнего UART проверить перемычки
 * платы, иначе два передатчика на одной линии. */

#define SERVO_X_MIN_MDEG   (-40000)
#define SERVO_X_MAX_MDEG   ( 40000)
#define SERVO_Y_MIN_MDEG   (-15000)
#define SERVO_Y_MAX_MDEG   ( 15000)

/* Калибровка импульсов под конкретное серво, проверять на стенде. */
#define SERVO_CENTER_US    1500
#define SERVO_US_PER_DEG_X100 1111   /* 11.11 мкс/град для 500..2500 мкс / 180 град */
#define SERVO_MIN_US       700
#define SERVO_MAX_US       2300

#define SLEW_MDEG_PER_SEC  120000    /* предел скорости доворота */
#define COMM_TIMEOUT_MS    300       /* нет валидных команд -> выход выкл, центр */
#define UART_BAUD          115200u
#define SYSCLK_HZ          16000000u /* HSI, серво и UART больше не надо */

#endif
