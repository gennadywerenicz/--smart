/* Board: заглушки под конкретную плату.
   Настоящий драйвер пишет человек по мануалу выбранного МК.
   Модель сюда пины и регистры не выдумывает. */
#ifndef BOARD_H
#define BOARD_H

#include <stdbool.h>

/* BOARD_PIN_ADC_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_ADC_1 (-1)
/* BOARD_PIN_BUTTON_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_BUTTON_1 (-1)
/* BOARD_PIN_DI_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_DI_1 (-1)
/* BOARD_PIN_DRIVER_ENABLE: назначить на реальной плате по мануалу. */
#define BOARD_PIN_DRIVER_ENABLE (-1)
/* BOARD_PIN_LED_STATUS: назначить на реальной плате по мануалу. */
#define BOARD_PIN_LED_STATUS (-1)
/* BOARD_PIN_POWER_GOOD: назначить на реальной плате по мануалу. */
#define BOARD_PIN_POWER_GOOD (-1)
/* BOARD_PIN_PROTECT_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_PROTECT_1 (-1)
/* BOARD_PIN_PWM_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_PWM_1 (-1)
/* BOARD_PIN_UART_RX: назначить на реальной плате по мануалу. */
#define BOARD_PIN_UART_RX (-1)
/* BOARD_PIN_UART_TX: назначить на реальной плате по мануалу. */
#define BOARD_PIN_UART_TX (-1)

void board_init_safe(void); /* псевдокод: все выходы безопасны до App */
void board_outputs_safe(void); /* псевдокод: запрет драйверов HW */
bool board_power_good(void); /* псевдокод: HW_POWER_GOOD */

#endif
