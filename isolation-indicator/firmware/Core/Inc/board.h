#ifndef BOARD_H
#define BOARD_H
#include <stdint.h>
#include <stdbool.h>
/* Железо STM32G031K8T6 на регистрах, без HAL: меньше кода, нечему ломаться,
 * собирается одним arm-none-eabi-gcc без библиотек ST. */
void board_init(void);                 /* такт HSI16, GPIO, ADC, USART2, IWDG, SysTick 1 мс */
uint32_t board_millis(void);
bool board_adc_read(uint8_t channel, uint16_t *raw); /* канал 0,1; false при таймауте */
bool board_adc_selftest(void);         /* внутренний VREFINT в разумных пределах */
void board_led(uint8_t pin, bool on);
void board_buzzer(bool on);
void board_uart_write(const char *s);
void board_watchdog_feed(void);
#endif
