/*
 * Прерывания G474: исправленные фрагменты к модулю INTERRUPTS-G474.md.
 * Не готовая прошивка. На железе не проверялось; синтаксис проверен
 * с заглушками LL, имена сверены с заголовками STM32G4.
 */
#include <stdint.h>
#include "stm32g4xx_ll_bus.h"
#include "stm32g4xx_ll_exti.h"
#include "stm32g4xx_ll_system.h"
#include "stm32g4xx_ll_usart.h"
#include "stm32g4xx_ll_tim.h"

/* Кнопка B1 Nucleo-G474RE: PC13, активная единица, внешняя подтяжка вниз,
 * нажатие — растущий фронт. Схема другой платы может быть обратной. */
static volatile uint32_t button_events;   /* счётчик, а не один флаг */

void button_exti13_init(void)
{
    LL_APB2_GRP1_EnableClock(LL_APB2_GRP1_PERIPH_SYSCFG);
    LL_SYSCFG_SetEXTISource(LL_SYSCFG_EXTI_PORTC, LL_SYSCFG_EXTI_LINE13);

    LL_EXTI_InitTypeDef exti = {0};
    exti.Line_0_31 = LL_EXTI_LINE_13;
    exti.LineCommand = ENABLE;
    exti.Mode = LL_EXTI_MODE_IT;
    exti.Trigger = LL_EXTI_TRIGGER_RISING;
    LL_EXTI_Init(&exti);

    NVIC_SetPriority(EXTI15_10_IRQn, 5);
    NVIC_EnableIRQ(EXTI15_10_IRQn);
}

void EXTI15_10_IRQHandler(void)
{
    if (LL_EXTI_IsActiveFlag_0_31(LL_EXTI_LINE_13)) {
        LL_EXTI_ClearFlag_0_31(LL_EXTI_LINE_13);  /* PR: запись единицы */
        button_events++;  /* антидребезг и логика — вне прерывания */
    }
}

/* UART: приём в кольцевой буфер, ORE считается и сбрасывается по RM. */
#define RX_BUF_SIZE 128U
static volatile uint8_t  rx_buf[RX_BUF_SIZE];
static volatile uint32_t rx_head;
static volatile uint32_t rx_overruns;

void USART2_IRQHandler(void)
{
    if (LL_USART_IsActiveFlag_ORE(USART2)) {
        LL_USART_ClearFlag_ORE(USART2);
        rx_overruns++;            /* потеря видна, а не молчит */
    }
    if (LL_USART_IsActiveFlag_RXNE(USART2)) {
        uint8_t b = LL_USART_ReceiveData8(USART2);
        uint32_t next = (rx_head + 1U) % RX_BUF_SIZE;
        rx_buf[rx_head] = b;      /* переполнение буфера — счётчик проекта */
        rx_head = next;
    }
}

/* Таймер: флаг update очищается LL-функцией, не read-modify-write SR. */
static volatile uint32_t tick_100ms;

void TIM6_DAC_IRQHandler(void)
{
    if (LL_TIM_IsActiveFlag_UPDATE(TIM6)) {
        LL_TIM_ClearFlag_UPDATE(TIM6);
        tick_100ms++;
    }
}
