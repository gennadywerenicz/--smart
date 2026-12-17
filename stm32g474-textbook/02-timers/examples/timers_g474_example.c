/*
 * Учебные образцы таймеров STM32G474 на LL.
 * Частоты передаются параметрами: проект обязан взять f_timclk из дерева RCC.
 * Это не готовая прошивка и не схема силовой части.
 */
#include <stdint.h>
#include "stm32g4xx_ll_bus.h"
#include "stm32g4xx_ll_gpio.h"
#include "stm32g4xx_ll_tim.h"

static volatile uint32_t tim6_ticks;

/* TIM6: периодическое событие и TRGO для ADC. PSC/ARR считает проект. */
void tim6_trgo_init(uint32_t prescaler, uint32_t autoreload, int use_irq)
{
    LL_APB1_GRP1_EnableClock(LL_APB1_GRP1_PERIPH_TIM6);

    LL_TIM_InitTypeDef tim = {0};
    tim.Prescaler = prescaler;
    tim.CounterMode = LL_TIM_COUNTERMODE_UP;
    tim.Autoreload = autoreload;
    tim.ClockDivision = LL_TIM_CLOCKDIVISION_DIV1;
    LL_TIM_Init(TIM6, &tim);

    LL_TIM_SetTriggerOutput(TIM6, LL_TIM_TRGO_UPDATE);
    LL_TIM_ClearFlag_UPDATE(TIM6);

    if (use_irq != 0) {
        LL_TIM_EnableIT_UPDATE(TIM6);
        NVIC_SetPriority(TIM6_DAC_IRQn, 3U);
        NVIC_EnableIRQ(TIM6_DAC_IRQn);
    }
    LL_TIM_EnableCounter(TIM6);
}

void TIM6_DAC_IRQHandler(void)
{
    if (LL_TIM_IsActiveFlag_UPDATE(TIM6) != 0U) {
        LL_TIM_ClearFlag_UPDATE(TIM6);
        tim6_ticks++;
    }
}

/* TIM3_CH1 на PA6, AF2. ARR задаёт период; CCR меняется без остановки таймера. */
void tim3_pwm_init(uint32_t prescaler, uint32_t autoreload)
{
    LL_APB1_GRP1_EnableClock(LL_APB1_GRP1_PERIPH_TIM3);
    LL_AHB2_GRP1_EnableClock(LL_AHB2_GRP1_PERIPH_GPIOA);

    LL_GPIO_InitTypeDef gpio = {0};
    gpio.Pin = LL_GPIO_PIN_6;
    gpio.Mode = LL_GPIO_MODE_ALTERNATE;
    gpio.Alternate = LL_GPIO_AF_2;
    gpio.Speed = LL_GPIO_SPEED_FREQ_HIGH;
    gpio.OutputType = LL_GPIO_OUTPUT_PUSHPULL;
    gpio.Pull = LL_GPIO_PULL_NO;
    LL_GPIO_Init(GPIOA, &gpio);

    LL_TIM_InitTypeDef tim = {0};
    tim.Prescaler = prescaler;
    tim.CounterMode = LL_TIM_COUNTERMODE_UP;
    tim.Autoreload = autoreload;
    tim.ClockDivision = LL_TIM_CLOCKDIVISION_DIV1;
    LL_TIM_Init(TIM3, &tim);
    LL_TIM_EnableARRPreload(TIM3);

    LL_TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = LL_TIM_OCMODE_PWM1;
    oc.OCState = LL_TIM_OCSTATE_ENABLE;
    oc.OCNState = LL_TIM_OCSTATE_DISABLE;
    oc.CompareValue = 0U;
    oc.OCPolarity = LL_TIM_OCPOLARITY_HIGH;
    oc.OCNPolarity = LL_TIM_OCPOLARITY_HIGH;
    oc.OCIdleState = LL_TIM_OCIDLESTATE_LOW;
    oc.OCNIdleState = LL_TIM_OCIDLESTATE_LOW;
    LL_TIM_OC_Init(TIM3, LL_TIM_CHANNEL_CH1, &oc);
    LL_TIM_OC_EnablePreload(TIM3, LL_TIM_CHANNEL_CH1);
    LL_TIM_EnableCounter(TIM3);
}

void tim3_pwm_set_permille(uint32_t permille)
{
    if (permille > 1000U) permille = 1000U;
    uint32_t period = LL_TIM_GetAutoReload(TIM3) + 1U;
    LL_TIM_OC_SetCompareCH1(TIM3, (period * permille) / 1000U);
}

/* TIM2 encoder на PA0/PA1, AF1. TIM2 32-битный. */
void tim2_encoder_init(void)
{
    LL_APB1_GRP1_EnableClock(LL_APB1_GRP1_PERIPH_TIM2);
    LL_AHB2_GRP1_EnableClock(LL_AHB2_GRP1_PERIPH_GPIOA);

    LL_GPIO_InitTypeDef gpio = {0};
    gpio.Pin = LL_GPIO_PIN_0 | LL_GPIO_PIN_1;
    gpio.Mode = LL_GPIO_MODE_ALTERNATE;
    gpio.Alternate = LL_GPIO_AF_1;
    gpio.Speed = LL_GPIO_SPEED_FREQ_LOW;
    gpio.Pull = LL_GPIO_PULL_UP; /* Только если схема энкодера так требует. */
    LL_GPIO_Init(GPIOA, &gpio);

    LL_TIM_SetAutoReload(TIM2, 0xFFFFFFFFU);
    LL_TIM_SetEncoderMode(TIM2, LL_TIM_ENCODERMODE_X4_TI12);
    LL_TIM_IC_SetFilter(TIM2, LL_TIM_CHANNEL_CH1, LL_TIM_IC_FILTER_FDIV8_N6);
    LL_TIM_IC_SetFilter(TIM2, LL_TIM_CHANNEL_CH2, LL_TIM_IC_FILTER_FDIV8_N6);
    LL_TIM_IC_SetPolarity(TIM2, LL_TIM_CHANNEL_CH1, LL_TIM_IC_POLARITY_RISING);
    LL_TIM_IC_SetPolarity(TIM2, LL_TIM_CHANNEL_CH2, LL_TIM_IC_POLARITY_RISING);
    LL_TIM_SetCounter(TIM2, 0U);
    LL_TIM_EnableCounter(TIM2);
}

int32_t tim2_encoder_delta(uint32_t *previous)
{
    uint32_t now = LL_TIM_GetCounter(TIM2);
    int32_t delta = (int32_t)(now - *previous);
    *previous = now;
    return delta; /* Деление на щелчки зависит от режима и энкодера. */
}

/*
 * Dead time: DTG кодируется нелинейно. Макрос считает код по частоте таймера,
 * CKD и требуемым наносекундам. Реальную паузу проверить осциллографом.
 */
uint32_t tim1_deadtime_code(uint32_t timclk_hz, uint32_t deadtime_ns)
{
    return __LL_TIM_CALC_DEADTIME(timclk_hz, LL_TIM_CLOCKDIVISION_DIV1,
                                  deadtime_ns);
}

void tim1_set_deadtime_ns(uint32_t timclk_hz, uint32_t deadtime_ns)
{
    LL_TIM_OC_SetDeadTime(TIM1, tim1_deadtime_code(timclk_hz, deadtime_ns));
}
