/*
 * Учебные образцы ADC STM32G474 на LL.
 * Предположения примера: PA0 = ADC1_IN1, VREF+ = VDDA, делитель NTC питается
 * от VDDA (ратиометрично), системные такты уже настроены проектом.
 * Это не готовая прошивка: нет main, тактирования ядра, TIM6 и обработки FAULT.
 */
#include <stdint.h>
#include "stm32g4xx_ll_adc.h"
#include "stm32g4xx_ll_bus.h"
#include "stm32g4xx_ll_dma.h"
#include "stm32g4xx_ll_gpio.h"
#include "stm32g4xx_ll_system.h"

#define ADC_TIMEOUT_LOOPS 100000U

/* Проект предоставляет задержку по RM для стабилизации регулятора ADC. */
extern void board_delay_us(uint32_t us);

static int adc_wait_flag(uint32_t (*flag)(const ADC_TypeDef *), int want_set)
{
    uint32_t timeout = ADC_TIMEOUT_LOOPS;
    while ((flag(ADC1) != 0U) != (want_set != 0)) {
        if (timeout-- == 0U) return -1;
    }
    return 0;
}

static int adc_calibrate_single_ended(void)
{
    if (LL_ADC_IsEnabled(ADC1) != 0U) {
        LL_ADC_Disable(ADC1);
        if (adc_wait_flag(LL_ADC_IsEnabled, 0) != 0) return -1;
    }
    LL_ADC_DisableDeepPowerDown(ADC1);
    LL_ADC_EnableInternalRegulator(ADC1);
    board_delay_us(20U); /* Значение уточнить по RM/datasheet для режима. */

    LL_ADC_StartCalibration(ADC1, LL_ADC_SINGLE_ENDED);
    return adc_wait_flag(LL_ADC_IsCalibrationOnGoing, 0);
}

static int adc_enable_ready(void)
{
    LL_ADC_ClearFlag_ADRDY(ADC1);
    LL_ADC_Enable(ADC1);
    if (adc_wait_flag(LL_ADC_IsActiveFlag_ADRDY, 1) != 0) return -1;
    LL_ADC_ClearFlag_ADRDY(ADC1);
    return 0;
}

static void adc_gpio_pa0(void)
{
    LL_AHB2_GRP1_EnableClock(LL_AHB2_GRP1_PERIPH_GPIOA);
    LL_AHB2_GRP1_EnableClock(LL_AHB2_GRP1_PERIPH_ADC12);

    LL_GPIO_InitTypeDef gpio = {0};
    gpio.Pin = LL_GPIO_PIN_0;
    gpio.Mode = LL_GPIO_MODE_ANALOG;
    gpio.Pull = LL_GPIO_PULL_NO;
    LL_GPIO_Init(GPIOA, &gpio);
}

/* Уровень 1: программный запуск, один канал. */
int adc_level1_init(void)
{
    adc_gpio_pa0();
    LL_ADC_SetCommonClock(__LL_ADC_COMMON_INSTANCE(ADC1),
                          LL_ADC_CLOCK_SYNC_PCLK_DIV4);

    LL_ADC_InitTypeDef adc = {0};
    adc.Resolution = LL_ADC_RESOLUTION_12B;
    adc.DataAlignment = LL_ADC_DATA_ALIGN_RIGHT;
    adc.LowPowerMode = LL_ADC_LP_MODE_NONE;
    if (LL_ADC_Init(ADC1, &adc) != SUCCESS) return -1;

    LL_ADC_REG_InitTypeDef reg = {0};
    reg.TriggerSource = LL_ADC_REG_TRIG_SOFTWARE;
    reg.SequencerLength = LL_ADC_REG_SEQ_SCAN_DISABLE;
    reg.SequencerDiscont = LL_ADC_REG_SEQ_DISCONT_DISABLE;
    reg.ContinuousMode = LL_ADC_REG_CONV_SINGLE;
    reg.DMAMode = LL_ADC_REG_DMA_TRANSFER_NONE;
    reg.Overrun = LL_ADC_REG_OVR_DATA_OVERWRITTEN;
    if (LL_ADC_REG_Init(ADC1, &reg) != SUCCESS) return -1;

    LL_ADC_REG_SetSequencerRanks(ADC1, LL_ADC_REG_RANK_1, LL_ADC_CHANNEL_1);
    /* Пример: sampling time считать по сопротивлению источника по RM. */
    LL_ADC_SetChannelSamplingTime(ADC1, LL_ADC_CHANNEL_1,
                                  LL_ADC_SAMPLINGTIME_92CYCLES_5);

    if (adc_calibrate_single_ended() != 0) return -1;
    return adc_enable_ready();
}

int adc_level1_read(uint16_t *raw12)
{
    LL_ADC_ClearFlag_EOC(ADC1);
    LL_ADC_REG_StartConversion(ADC1);
    if (adc_wait_flag(LL_ADC_IsActiveFlag_EOC, 1) != 0) return -1;
    *raw12 = (uint16_t)LL_ADC_REG_ReadConversionData12(ADC1);
    LL_ADC_ClearFlag_EOC(ADC1);
    return 0;
}

/*
 * Отдельная функция VREFBUF. Включать только если схема платы и диапазон
 * входа это допускают. После включения делитель от VDDA не ратиометричен.
 */
int adc_vrefbuf_2048_init(void)
{
    LL_APB2_GRP1_EnableClock(LL_APB2_GRP1_PERIPH_SYSCFG);
    LL_VREFBUF_SetVoltageScaling(LL_VREFBUF_VOLTAGE_SCALE0); /* 2.048 V */
    LL_VREFBUF_Enable();

    uint32_t timeout = ADC_TIMEOUT_LOOPS;
    while (LL_VREFBUF_IsVREFReady() == 0U) {
        if (timeout-- == 0U) return -1;
    }
    return 0;
}

/* Уровень 2: TIM6 TRGO + oversampling 16/shift 2 + DMA кольцевой буфер. */
#define ADC_DMA_LEN 4U
static volatile uint16_t adc_dma_buf[ADC_DMA_LEN];
static volatile uint32_t adc_frame_counter;

int adc_level2_init(void)
{
    adc_gpio_pa0();
    LL_AHB1_GRP1_EnableClock(LL_AHB1_GRP1_PERIPH_DMA1);
    LL_AHB1_GRP1_EnableClock(LL_AHB1_GRP1_PERIPH_DMAMUX1);

    LL_ADC_SetCommonClock(__LL_ADC_COMMON_INSTANCE(ADC1),
                          LL_ADC_CLOCK_SYNC_PCLK_DIV4);

    LL_ADC_InitTypeDef adc = {0};
    adc.Resolution = LL_ADC_RESOLUTION_12B;
    adc.DataAlignment = LL_ADC_DATA_ALIGN_RIGHT;
    adc.LowPowerMode = LL_ADC_LP_MODE_NONE;
    if (LL_ADC_Init(ADC1, &adc) != SUCCESS) return -1;

    LL_ADC_REG_InitTypeDef reg = {0};
    reg.TriggerSource = LL_ADC_REG_TRIG_EXT_TIM6_TRGO;
    reg.SequencerLength = LL_ADC_REG_SEQ_SCAN_DISABLE;
    reg.SequencerDiscont = LL_ADC_REG_SEQ_DISCONT_DISABLE;
    reg.ContinuousMode = LL_ADC_REG_CONV_SINGLE;
    reg.DMAMode = LL_ADC_REG_DMA_TRANSFER_UNLIMITED;
    reg.Overrun = LL_ADC_REG_OVR_DATA_OVERWRITTEN;
    if (LL_ADC_REG_Init(ADC1, &reg) != SUCCESS) return -1;

    LL_ADC_REG_SetSequencerRanks(ADC1, LL_ADC_REG_RANK_1, LL_ADC_CHANNEL_1);
    LL_ADC_SetChannelSamplingTime(ADC1, LL_ADC_CHANNEL_1,
                                  LL_ADC_SAMPLINGTIME_92CYCLES_5);

    /* Результат: шкала примерно 14 бит, максимум около 16380. */
    LL_ADC_SetOverSamplingScope(ADC1, LL_ADC_OVS_GRP_REGULAR_CONTINUED);
    LL_ADC_ConfigOverSamplingRatioShift(ADC1, LL_ADC_OVS_RATIO_16,
                                        LL_ADC_OVS_SHIFT_RIGHT_2);

    if (adc_calibrate_single_ended() != 0) return -1;

    LL_DMA_InitTypeDef dma = {0};
    dma.PeriphOrM2MSrcAddress = LL_ADC_DMA_GetRegAddr(
        ADC1, LL_ADC_DMA_REG_REGULAR_DATA);
    dma.MemoryOrM2MDstAddress = (uint32_t)(uintptr_t)adc_dma_buf;
    dma.Direction = LL_DMA_DIRECTION_PERIPH_TO_MEMORY;
    dma.Mode = LL_DMA_MODE_CIRCULAR;
    dma.PeriphOrM2MSrcIncMode = LL_DMA_PERIPH_NOINCREMENT;
    dma.MemoryOrM2MDstIncMode = LL_DMA_MEMORY_INCREMENT;
    dma.PeriphOrM2MSrcDataSize = LL_DMA_PDATAALIGN_HALFWORD;
    dma.MemoryOrM2MDstDataSize = LL_DMA_MDATAALIGN_HALFWORD;
    dma.NbData = ADC_DMA_LEN;
    dma.Priority = LL_DMA_PRIORITY_HIGH;
    if (LL_DMA_Init(DMA1, LL_DMA_CHANNEL_1, &dma) != SUCCESS) return -1;

    LL_DMA_SetPeriphRequest(DMA1, LL_DMA_CHANNEL_1, LL_DMAMUX_REQ_ADC1);
    LL_DMA_EnableIT_TC(DMA1, LL_DMA_CHANNEL_1);
    NVIC_EnableIRQ(DMA1_Channel1_IRQn);
    LL_DMA_EnableChannel(DMA1, LL_DMA_CHANNEL_1);

    return adc_enable_ready();
    /* После этого проект настраивает TIM6 TRGO update и запускает TIM6. */
}

void DMA1_Channel1_IRQHandler(void)
{
    if (LL_DMA_IsActiveFlag_TC1(DMA1) != 0U) {
        LL_DMA_ClearFlag_TC1(DMA1);
        adc_frame_counter++;
    }
}

/* Возвращает последний результат и номер кадра; возраст проверяет логика. */
uint16_t adc_level2_latest(uint32_t *frame_counter)
{
    *frame_counter = adc_frame_counter;
    return adc_dma_buf[ADC_DMA_LEN - 1U];
}
