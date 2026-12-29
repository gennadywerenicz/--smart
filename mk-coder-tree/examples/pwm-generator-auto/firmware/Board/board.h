/* Board: заглушки под конкретную плату.
   Настоящий драйвер пишет человек по мануалу выбранного МК.
   Модель сюда пины и регистры не выдумывает. */
#ifndef BOARD_H
#define BOARD_H

#include <stdbool.h>

/* BOARD_PIN_BUTTON_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_BUTTON_1 (-1)
/* BOARD_PIN_DI_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_DI_1 (-1)
/* BOARD_PIN_DRIVER_ENABLE: назначить на реальной плате по мануалу. */
#define BOARD_PIN_DRIVER_ENABLE (-1)
/* BOARD_PIN_ENCODER_A: назначить на реальной плате по мануалу. */
#define BOARD_PIN_ENCODER_A (-1)
/* BOARD_PIN_ENCODER_B: назначить на реальной плате по мануалу. */
#define BOARD_PIN_ENCODER_B (-1)
/* BOARD_PIN_I2C_SCL: назначить на реальной плате по мануалу. */
#define BOARD_PIN_I2C_SCL (-1)
/* BOARD_PIN_I2C_SDA: назначить на реальной плате по мануалу. */
#define BOARD_PIN_I2C_SDA (-1)
/* BOARD_PIN_LED_STATUS: назначить на реальной плате по мануалу. */
#define BOARD_PIN_LED_STATUS (-1)
/* BOARD_PIN_POWER_GOOD: назначить на реальной плате по мануалу. */
#define BOARD_PIN_POWER_GOOD (-1)
/* BOARD_PIN_PROTECT_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_PROTECT_1 (-1)
/* BOARD_PIN_PWM_1: назначить на реальной плате по мануалу. */
#define BOARD_PIN_PWM_1 (-1)

void board_init_safe(void); /* псевдокод: все выходы безопасны до App */
void board_outputs_safe(void); /* псевдокод: запрет драйверов HW */
bool board_power_good(void); /* псевдокод: HW_POWER_GOOD */

#endif
