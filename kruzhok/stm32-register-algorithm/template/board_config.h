/* board_config.h — все пины и константы платы в одном месте.
 * Значения ниже — пример под Nucleo-G474RE, сверять со своей платой
 * и datasheet перед включением. AF-номера — из таблицы alternate
 * functions именно этого пина, а не «вообще для UART». */
#ifndef BOARD_CONFIG_H
#define BOARD_CONFIG_H

/* LED: PA5 на Nucleo-G474RE (LD2). */
#define LED_GPIO_PORT   GPIOA
#define LED_PIN         5u

/* UART лог: USART2, PA2=TX, PA3=RX, AF7 (сверить по datasheet).
 * На Nucleo-G474RE USART2 выведен на виртуальный COM ST-LINK. */
#define LOG_USART       USART2
#define LOG_TX_PIN      2u
#define LOG_RX_PIN      3u
#define LOG_AF          7u
#define LOG_BAUD        115200u

/* TODO: TIM для ШИМ и ADC канал под свою плату.
 * Пример: TIM2 CH1 на PA0 AF1; ADC1 IN1 на PA0 — один пин на двоих
 * не делят, выбрать разные пины под реальную схему. */
#define PWM_TIM         TIM2
#define ADC_CHANNEL     1u

/* Целевая частота ядра. Под неё считаются flash latency,
 * voltage scaling и все делители — см. clock_init() в main.c. */
#define SYSCLK_HZ       170000000u

#endif /* BOARD_CONFIG_H */
