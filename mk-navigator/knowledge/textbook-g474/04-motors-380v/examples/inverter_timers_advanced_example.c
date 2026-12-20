/*
 * Продвинутые таймеры G474: исправленные фрагменты к модулю
 * INVERTER-380V-AND-TIMERS-ADVANCED-G474.md.
 *
 * НЕ прошивка привода и НЕ силовая схема. Пины/AF, драйверы, защиты и
 * безопасные состояния задаются проектом платы. На железе не проверялось;
 * синтаксис проверен с заглушками LL, имена сверены с заголовками STM32G4.
 */
#include <stdint.h>
#include "stm32g4xx_ll_tim.h"
#include "stm32g4xx_ll_dma.h"
#include "stm32g4xx_ll_bus.h"
#include "stm32g4xx_ll_rcc.h"
#include "stm32g4xx_ll_iwdg.h"
#include "stm32g4xx_ll_exti.h"
#include "stm32g4xx_ll_hrtim.h"

/* Фактическая частота таймера: с учётом удвоения APB, задаётся проектом. */
#define TIM_CLK_HZ        170000000U
#define PWM_FREQ_HZ       8000U
/* Center-aligned: период = 2*(ARR+1) тактов. */
#define PWM_ARR           ((TIM_CLK_HZ / (2U * PWM_FREQ_HZ)) - 1U)   /* 10624 */
#define DEADTIME_NS       1000U  /* пример; значение — по ключу и драйверу */

/* TIM1: три фазы, center-aligned, dead time макросом, break аппаратно.
 * Выходы НЕ включаются здесь: MOE ставит только логика безопасности
 * после проверок питания драйверов, шины и отсутствия аварии. */
void tim1_three_phase_init(void)
{
    LL_APB2_GRP1_EnableClock(LL_APB2_GRP1_PERIPH_TIM1);

    LL_TIM_InitTypeDef tim = {0};
    tim.Prescaler = 0;
    tim.CounterMode = LL_TIM_COUNTERMODE_CENTER_UP;
    tim.Autoreload = PWM_ARR;
    tim.ClockDivision = LL_TIM_CLOCKDIVISION_DIV1;      /* не DIV_1 */
    tim.RepetitionCounter = 1; /* update реже периода счёта: учесть в TRGO/ADC */
    LL_TIM_Init(TIM1, &tim);

    LL_TIM_OC_InitTypeDef oc = {0};
    oc.OCMode = LL_TIM_OCMODE_PWM1;
    oc.OCState = LL_TIM_OCSTATE_ENABLE;
    oc.OCNState = LL_TIM_OCSTATE_ENABLE;
    oc.CompareValue = (PWM_ARR + 1U) / 2U;              /* ~50%: ноль фазы */
    oc.OCPolarity = LL_TIM_OCPOLARITY_HIGH;
    oc.OCNPolarity = LL_TIM_OCPOLARITY_HIGH;
    oc.OCIdleState = LL_TIM_OCIDLESTATE_LOW;
    oc.OCNIdleState = LL_TIM_OCIDLESTATE_LOW;
    LL_TIM_OC_Init(TIM1, LL_TIM_CHANNEL_CH1, &oc);
    LL_TIM_OC_Init(TIM1, LL_TIM_CHANNEL_CH2, &oc);
    LL_TIM_OC_Init(TIM1, LL_TIM_CHANNEL_CH3, &oc);

    /* DTG кодируется нелинейно: считать макросом, не "нс / 5,88". */
    LL_TIM_OC_SetDeadTime(TIM1,
        __LL_TIM_CALC_DEADTIME(TIM_CLK_HZ, LL_TIM_CLOCKDIVISION_DIV1,
                               DEADTIME_NS));

    /* Источники и полярности break задаются схемой защит проекта. */
    LL_TIM_ConfigBRK(TIM1, LL_TIM_BREAK_POLARITY_LOW,
                     LL_TIM_BREAK_FILTER_FDIV1_N2, LL_TIM_BREAK_AFMODE_INPUT);
    LL_TIM_EnableBRK(TIM1);
    LL_TIM_ConfigBRK2(TIM1, LL_TIM_BREAK2_POLARITY_HIGH,
                      LL_TIM_BREAK2_FILTER_FDIV1_N2, LL_TIM_BREAK2_AFMODE_INPUT);
    LL_TIM_EnableBRK2(TIM1);
    LL_TIM_EnableIT_BRK(TIM1);
    NVIC_SetPriority(TIM1_BRK_IRQn, 0);
    NVIC_EnableIRQ(TIM1_BRK_IRQn);

    LL_TIM_SetTriggerOutput(TIM1, LL_TIM_TRGO_UPDATE);  /* фаза замера ADC — проверить */
    /* LL_TIM_EnableAllOutputs(TIM1);  -- только из логики безопасности */
    LL_TIM_EnableCounter(TIM1);
}

void TIM1_BRK_IRQHandler(void)
{
    /* ШИМ уже снят аппаратно. Здесь только фиксация и запрет перезапуска. */
    if (LL_TIM_IsActiveFlag_BRK(TIM1))  { LL_TIM_ClearFlag_BRK(TIM1); }
    if (LL_TIM_IsActiveFlag_BRK2(TIM1)) { LL_TIM_ClearFlag_BRK2(TIM1); }
    LL_TIM_DisableAllOutputs(TIM1);
}

/* DMA burst: DMA пишет в DMAR, таймер раскладывает по CCR1..CCR3.
 * Адрес назначения — DMAR, а не &TIM1->CCR1. Таблица не меняется
 * посреди передачи: обновлять в безопасной точке или двойным буфером. */
static volatile uint32_t ccr_table[3];

void tim1_dma_burst_init(void)
{
    LL_AHB1_GRP1_EnableClock(LL_AHB1_GRP1_PERIPH_DMA1);
    LL_AHB1_GRP1_EnableClock(LL_AHB1_GRP1_PERIPH_DMAMUX1);

    ccr_table[0] = ccr_table[1] = ccr_table[2] = (PWM_ARR + 1U) / 2U;

    LL_DMA_InitTypeDef dma = {0};
    dma.PeriphOrM2MSrcAddress = (uint32_t)&TIM1->DMAR;  /* периферия */
    dma.MemoryOrM2MDstAddress = (uint32_t)ccr_table;    /* память */
    dma.Direction = LL_DMA_DIRECTION_MEMORY_TO_PERIPH;
    dma.Mode = LL_DMA_MODE_NORMAL;      /* повторный запуск — по событию проекта */
    dma.PeriphOrM2MSrcIncMode = LL_DMA_PERIPH_NOINCREMENT;
    dma.MemoryOrM2MDstIncMode = LL_DMA_MEMORY_INCREMENT;
    dma.PeriphOrM2MSrcDataSize = LL_DMA_PDATAALIGN_WORD;
    dma.MemoryOrM2MDstDataSize = LL_DMA_MDATAALIGN_WORD;
    dma.NbData = 3;
    dma.Priority = LL_DMA_PRIORITY_VERYHIGH;
    LL_DMA_Init(DMA1, LL_DMA_CHANNEL_2, &dma);
    LL_DMA_SetPeriphRequest(DMA1, LL_DMA_CHANNEL_2, LL_DMAMUX_REQ_TIM1_UP);

    LL_TIM_ConfigDMABurst(TIM1, LL_TIM_DMABURST_BASEADDR_CCR1,
                          LL_TIM_DMABURST_LENGTH_3TRANSFERS);
    LL_TIM_EnableDMAReq_UPDATE(TIM1);
    LL_DMA_EnableChannel(DMA1, LL_DMA_CHANNEL_2);
}

/* CSS + IWDG. LSI имеет большой разброс: таймаут считать по худшему случаю
 * из datasheet, а не по номинальным 32 кГц. */
void safety_init(void)
{
    LL_RCC_HSE_EnableCSS();             /* не LL_RCC_EnableCSS */

    LL_RCC_LSI_Enable();
    while (!LL_RCC_LSI_IsReady()) { /* в проекте — с таймаутом */ }

    LL_IWDG_EnableWriteAccess(IWDG);
    LL_IWDG_SetPrescaler(IWDG, LL_IWDG_PRESCALER_32);
    LL_IWDG_SetReloadCounter(IWDG, 1250);
    while (!LL_IWDG_IsReady(IWDG)) { /* ждать PVU/RVU, с таймаутом */ }
    LL_IWDG_ReloadCounter(IWDG);
    LL_IWDG_Enable(IWDG);               /* старт ключом, пары Enable+Start нет */
}

void NMI_Handler(void)
{
    if (LL_RCC_IsActiveFlag_HSECSS()) {
        LL_RCC_ClearFlag_HSECSS();
        LL_TIM_DisableAllOutputs(TIM1); /* сначала снять ШИМ, потом авария */
        /* Система на HSI: привод не продолжать, только безопасный останов. */
    }
}

/* Z-индекс энкодера на EXTI2 (PA2): источник, фронт и NVIC настраиваются
 * явно. Счётчик на ходу не сбрасывать: фиксировать позицию индекса. */
static volatile uint32_t encoder_index_pos;
static volatile uint8_t  encoder_index_seen;

void encoder_z_exti_init(void)
{
    LL_EXTI_InitTypeDef exti = {0};
    exti.Line_0_31 = LL_EXTI_LINE_2;
    exti.LineCommand = ENABLE;
    exti.Mode = LL_EXTI_MODE_IT;
    exti.Trigger = LL_EXTI_TRIGGER_RISING;
    LL_EXTI_Init(&exti);
    /* Источник PA2 для EXTI2 задаётся через SYSCFG в проекте платы. */
    NVIC_SetPriority(EXTI2_IRQn, 3);
    NVIC_EnableIRQ(EXTI2_IRQn);
}

void EXTI2_IRQHandler(void)
{
    if (LL_EXTI_IsActiveFlag_0_31(LL_EXTI_LINE_2)) {
        LL_EXTI_ClearFlag_0_31(LL_EXTI_LINE_2);
        encoder_index_pos = LL_TIM_GetCounter(TIM2);  /* TIM2 32-битный */
        encoder_index_seen = 1;
    }
}

/* Master-slave TIM1 -> TIM8: для TIM8 ITR0 = TIM1 по таблице RM0440,
 * для каждой пары проверять свою карту ITR. Trigger mode только
 * стартует счётчик; фаза ШИМ требует одинаковых PSC/ARR и preload. */
void tim8_slave_of_tim1_init(void)
{
    LL_APB2_GRP1_EnableClock(LL_APB2_GRP1_PERIPH_TIM8);

    LL_TIM_InitTypeDef tim8 = {0};
    tim8.Prescaler = 0;
    tim8.CounterMode = LL_TIM_COUNTERMODE_CENTER_UP;
    tim8.Autoreload = PWM_ARR;
    tim8.ClockDivision = LL_TIM_CLOCKDIVISION_DIV1;
    LL_TIM_Init(TIM8, &tim8);

    LL_TIM_SetTriggerInput(TIM8, LL_TIM_TS_ITR0);
    LL_TIM_SetSlaveMode(TIM8, LL_TIM_SLAVEMODE_TRIGGER);
    LL_TIM_SetTriggerOutput(TIM1, LL_TIM_TRGO_UPDATE);
    /* Каналы, dead time, break и MOE TIM8 — как у TIM1, из проекта. */
}

/* HRTIM: калибровка DLL с ожиданием флага и таймаутом. Период и dead time
 * считаются от фактической частоты HRTIM и prescaler; dead time пишется
 * кодом поля DT, а не "напрямую в наносекундах". */
int hrtim_dll_calibrate(void)
{
    LL_APB2_GRP1_EnableClock(LL_APB2_GRP1_PERIPH_HRTIM1);
    LL_HRTIM_ConfigDLLCalibration(HRTIM1,
        LL_HRTIM_DLLCALIBRATION_RATE_3 |
        LL_HRTIM_DLLCALIBRATION_MODE_CONTINUOUS);
    LL_HRTIM_StartDLLCalibration(HRTIM1);
    uint32_t timeout = 100000U;
    while (!LL_HRTIM_IsActiveFlag_DLLRDY(HRTIM1)) {
        if (--timeout == 0U) { return -1; }
    }
    LL_HRTIM_ClearFlag_DLLRDY(HRTIM1);
    return 0;
}
