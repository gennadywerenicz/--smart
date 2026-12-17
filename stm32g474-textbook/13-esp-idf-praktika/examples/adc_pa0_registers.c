/* STM32G474: PA0 = ADC1_IN1, одиночное преобразование на регистрах.
 * Учебный фрагмент: тактовая схема проекта должна дать допустимую
 * частоту ADC при CKMODE=HCLK/4. Задержка регулятора задаётся вызывающим
 * кодом по RM0440 и фактической частоте ядра.
 */
#include <stdint.h>
#include "stm32g474xx.h"

static int wait_flag_clear(volatile uint32_t *reg, uint32_t mask, uint32_t timeout)
{
    while ((*reg & mask) != 0U) {
        if (timeout-- == 0U) return -1;
    }
    return 0;
}

static int wait_flag_set(volatile uint32_t *reg, uint32_t mask, uint32_t timeout)
{
    while ((*reg & mask) == 0U) {
        if (timeout-- == 0U) return -1;
    }
    return 0;
}

int adc1_pa0_init_registers(uint32_t regulator_delay_loops)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_ADC12EN;
    (void)RCC->AHB2ENR;

    /* PA0 analog, без подтяжки. */
    GPIOA->MODER |= (3UL << GPIO_MODER_MODE0_Pos);
    GPIOA->PUPDR &= ~GPIO_PUPDR_PUPD0_Msk;

    /* ADC clock: synchronous HCLK/4. Проверить предел по RM0440. */
    ADC12_COMMON->CCR = (ADC12_COMMON->CCR & ~ADC_CCR_CKMODE_Msk) |
                        (1UL << ADC_CCR_CKMODE_Pos);

    if ((ADC1->CR & ADC_CR_ADEN) != 0U) return -2;

    ADC1->CR &= ~ADC_CR_DEEPPWD;
    ADC1->CR |= ADC_CR_ADVREGEN;
    while (regulator_delay_loops-- != 0U) {
        __NOP();
    }

    /* Калибровка single-ended при выключенном ADC. */
    ADC1->CR &= ~ADC_CR_ADCALDIF;
    ADC1->CR |= ADC_CR_ADCAL;
    if (wait_flag_clear(&ADC1->CR, ADC_CR_ADCAL, 1000000U) != 0) return -3;

    /* Канал 1: длинная выборка 640.5 циклов для высокоомного источника. */
    ADC1->SMPR1 = (ADC1->SMPR1 & ~ADC_SMPR1_SMP1_Msk) |
                  (7UL << ADC_SMPR1_SMP1_Pos);

    /* Regular sequencer: один канал, SQ1 = ADC1_IN1. */
    ADC1->SQR1 = (1UL << ADC_SQR1_SQ1_Pos);

    ADC1->ISR = ADC_ISR_ADRDY;
    ADC1->CR |= ADC_CR_ADEN;
    if (wait_flag_set(&ADC1->ISR, ADC_ISR_ADRDY, 1000000U) != 0) return -4;
    return 0;
}

int adc1_pa0_read_raw(uint16_t *out_raw)
{
    if (out_raw == 0) return -1;
    ADC1->ISR = ADC_ISR_EOC;
    ADC1->CR |= ADC_CR_ADSTART;
    if (wait_flag_set(&ADC1->ISR, ADC_ISR_EOC, 1000000U) != 0) return -2;
    *out_raw = (uint16_t)ADC1->DR;
    return 0;
}
