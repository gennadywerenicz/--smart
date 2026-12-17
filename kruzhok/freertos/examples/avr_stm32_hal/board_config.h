#ifndef AVR_BOARD_CONFIG_H
#define AVR_BOARD_CONFIG_H

/* АВР = автоматический ввод резерва.
 * Учебный пример кооперативного планировщика на STM32: HAL + регистры,
 * миллисекундный тик HAL_GetTick()/SysTick, без блокирующих задержек.
 *
 * Пины, пороги и времена ниже - ЗАГЛУШКИ под конкретный проект.
 * Нормы напряжения, частоты и задержек здесь не задаются: их берёт
 * проектировщик из ТЗ, документации сети/генератора и контакторов.
 * Пока пороги равны нулю, пример считает конфигурацию незаданной
 * и держит оба контактора выключенными (безопасное состояние).
 */

#ifdef AVR_HOST_TEST
#include <stdint.h>
#include <stdbool.h>
typedef struct GPIO_TypeDef GPIO_TypeDef;
typedef enum { GPIO_PIN_RESET = 0, GPIO_PIN_SET = 1 } GPIO_PinState;
#define GPIO_PIN_0  ((uint16_t)0x0001U)
#define GPIO_PIN_1  ((uint16_t)0x0002U)
#define GPIO_PIN_2  ((uint16_t)0x0004U)
#define GPIO_PIN_3  ((uint16_t)0x0008U)
#define GPIO_PIN_4  ((uint16_t)0x0010U)
#define GPIO_PIN_5  ((uint16_t)0x0020U)
extern GPIO_TypeDef avr_host_gpioa;
#define GPIOA (&avr_host_gpioa)
uint32_t HAL_GetTick(void);
GPIO_PinState HAL_GPIO_ReadPin(GPIO_TypeDef *port, uint16_t pin);
void HAL_GPIO_WritePin(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState state);
#else
#include "main.h" /* HAL, CMSIS-регистры, пины из CubeMX/проекта */
#endif

/* Выходы управления контакторами и индикацией: сверить со схемой. */
#define AVR_MAIN_CONTACTOR_PORT     GPIOA
#define AVR_MAIN_CONTACTOR_PIN      GPIO_PIN_0
#define AVR_RESERVE_CONTACTOR_PORT  GPIOA
#define AVR_RESERVE_CONTACTOR_PIN   GPIO_PIN_1
#define AVR_LED_MAIN_PORT           GPIOA
#define AVR_LED_MAIN_PIN            GPIO_PIN_2
#define AVR_LED_RESERVE_PORT        GPIOA
#define AVR_LED_RESERVE_PIN         GPIO_PIN_3
#define AVR_LED_FAULT_PORT          GPIOA
#define AVR_LED_FAULT_PIN           GPIO_PIN_4
#define AVR_MANUAL_STOP_PORT        GPIOA
#define AVR_MANUAL_STOP_PIN         GPIO_PIN_5 /* активный уровень - по схеме */

/* Периоды кооперативных задач, мс. */
#define AVR_SAMPLE_PERIOD_MS        10U
#define AVR_STATE_PERIOD_MS         10U
#define AVR_INDICATION_PERIOD_MS    250U

/* Параметры АВР: заполняет проект, здесь норм нет.
 * Нулевые пороги/времена = конфигурация не задана, контакторы выключены. */
typedef struct {
    uint32_t main_voltage_min_mv;  /* нижний порог потери основного ввода */
    uint32_t main_voltage_hyst_mv; /* гистерезис возврата */
    uint32_t main_freq_min_mhz;    /* нижний порог частоты, миллигерцы */
    uint32_t main_freq_hyst_mhz;
    uint32_t loss_confirm_ms;      /* подтверждение потери ввода */
    uint32_t reserve_ready_delay_ms; /* резерв готов и стабилен */
    uint32_t return_delay_ms;      /* основной ввод стабилен перед возвратом */
    uint32_t switch_dead_time_ms;  /* пауза: оба контактора выключены */
    uint32_t feedback_timeout_ms;  /* ожидание подтверждения контактора */
} avr_config_t;

#endif
