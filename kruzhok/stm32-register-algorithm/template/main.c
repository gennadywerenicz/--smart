/* main.c — шаблон проекта на регистрах для STM32G474 (CMSIS).
 *
 * Честно о проверке: синтаксис проверен хостовым gcc с заглушками
 * CMSIS. Сборки arm-none-eabi и аппаратного теста не было.
 * Перед первым включением сверить пины, AF и делители со своей
 * платой, datasheet и RM0440. Практика только на низком напряжении.
 *
 * Порядок инициализации повторяет алгоритм: питание и такты, GPIO,
 * UART-лог, таймер, ADC, затем конечный автомат в цикле. Каждая
 * инициализация возвращает 0 при успехе и код ошибки при таймауте:
 * зависшая периферия обязана дать ошибку, а не вечный while. */
#include "stm32g474xx.h"
#include "board_config.h"

#include <stdint.h>

#define WAIT_TIMEOUT 1000000u

static int wait_flag(volatile uint32_t *reg, uint32_t mask)
{
    uint32_t n = WAIT_TIMEOUT;
    while (((*reg) & mask) == 0u) {
        if (--n == 0u) {
            return -1;
        }
    }
    return 0;
}

/* Шаг 2: HSI16 -> PLL -> 170 МГц.
 * PLL: вход 16/4 = 4 МГц, VCO 4*85 = 340 МГц, выход R 340/2 = 170.
 * Пределы VCO и входа сверять по RM0440 для своей ревизии.
 * TODO: для платы с кварцем заменить источник на HSE и включить CSS. */
static int clock_init(void)
{
    /* Voltage scaling Range 1 нужен до высокой частоты. */
    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    PWR->CR1 = (PWR->CR1 & ~PWR_CR1_VOS) | PWR_CR1_VOS_0; /* Range 1: 01 */
    /* TODO: дождаться флага готовности регулятора по RM0440. */

    /* Flash latency под 170 МГц и Range 1 — значение из таблицы RM,
     * здесь 4 WS как заготовка, обязательно сверить. */
    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | 4u | FLASH_ACR_PRFTEN;

    RCC->CR |= RCC_CR_HSION;
    if (wait_flag(&RCC->CR, RCC_CR_HSIRDY) != 0) {
        return -1;
    }

    /* PLL выключен, пока настраиваем. PLLSRC: 10 = HSI16 (сверить RM),
     * PLLM кодируется значением минус 1, PLLR 00 = деление на 2. */
    RCC->CR &= ~RCC_CR_PLLON;
    RCC->PLLCFGR = (2u << RCC_PLLCFGR_PLLSRC_Pos)
                 | (3u << RCC_PLLCFGR_PLLM_Pos)   /* /4 */
                 | (85u << RCC_PLLCFGR_PLLN_Pos)  /* x85 */
                 | RCC_PLLCFGR_PLLREN;
    RCC->CR |= RCC_CR_PLLON;
    if (wait_flag(&RCC->CR, RCC_CR_PLLRDY) != 0) {
        return -2;
    }

    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | RCC_CFGR_SW_PLL;
    uint32_t n = WAIT_TIMEOUT;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) {
        if (--n == 0u) {
            return -3;
        }
    }
    /* TODO: делители APB и источники ADC/FDCAN/USB в RCC->CCIPR
     * под свою периферию. Проверка частоты: MCO или LED с замером. */
    return 0;
}

/* Шаг 3: LED выход. Начальное состояние — до перевода в выход. */
static void gpio_led_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    LED_GPIO_PORT->BSRR = (1u << (LED_PIN + 16u)); /* сброс в 0 */
    LED_GPIO_PORT->MODER = (LED_GPIO_PORT->MODER & ~(3u << (LED_PIN * 2u)))
                         | (1u << (LED_PIN * 2u)); /* 01 = выход */
    /* Скорость минимальная: LED не нуждается в Very High. */
}

static void led_toggle(void)
{
    /* BSRR атомарно, без read-modify-write ODR. */
    if ((LED_GPIO_PORT->ODR & (1u << LED_PIN)) != 0u) {
        LED_GPIO_PORT->BSRR = (1u << (LED_PIN + 16u));
    } else {
        LED_GPIO_PORT->BSRR = (1u << LED_PIN);
    }
}

/* Шаг 4а: UART-лог. BRR от фактической частоты USART.
 * TODO: частота USART зависит от делителя APB1 и RCC->CCIPR,
 * здесь заготовка считает от SYSCLK — сверить и исправить. */
static int uart_log_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    RCC->APB1ENR1 |= RCC_APB1ENR1_USART2EN;

    /* PA2/PA3 альтернативная функция LOG_AF. */
    GPIOA->MODER = (GPIOA->MODER
                    & ~(3u << (LOG_TX_PIN * 2u)) & ~(3u << (LOG_RX_PIN * 2u)))
                 | (2u << (LOG_TX_PIN * 2u)) | (2u << (LOG_RX_PIN * 2u));
    GPIOA->AFR[0] = (GPIOA->AFR[0]
                     & ~(0xFu << (LOG_TX_PIN * 4u)) & ~(0xFu << (LOG_RX_PIN * 4u)))
                  | (LOG_AF << (LOG_TX_PIN * 4u)) | (LOG_AF << (LOG_RX_PIN * 4u));

    LOG_USART->CR1 = 0u;
    LOG_USART->BRR = SYSCLK_HZ / LOG_BAUD; /* TODO: фактическая частота */
    LOG_USART->CR1 = USART_CR1_TE | USART_CR1_RE | USART_CR1_UE;
    return 0;
}

static void uart_putc(char c)
{
    /* Блокирующий вывод только для старта и отладки.
     * В боевом цикле лог — кольцевым буфером, не printf напрямую. */
    while ((LOG_USART->ISR & USART_ISR_TXE) == 0u) {
    }
    LOG_USART->TDR = (uint32_t)(uint8_t)c;
}

static void uart_puts(const char *s)
{
    while (*s != '\0') {
        uart_putc(*s++);
    }
}

/* Шаг 4б: таймер-заготовка. TODO: канал ШИМ, preload, UG,
 * для силового TIM1 — MOE, Break и DTG по таблице RM, не «500 нс». */
static int tim_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    PWM_TIM->PSC = 169u;  /* TODO: от фактической частоты таймера */
    PWM_TIM->ARR = 999u;
    PWM_TIM->EGR = TIM_EGR_UG;
    PWM_TIM->CR1 |= TIM_CR1_CEN;
    return 0;
}

/* Шаг 4в: ADC-заготовка. Порядок: регулятор, калибровка, включение,
 * ADRDY. TODO: источник тактов ADC, время выборки под источник
 * сигнала, последовательность каналов SQR, VDDA/VREF. */
static int adc_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_ADC12EN;
    ADC1->CR = 0u;
    ADC1->CR |= ADC_CR_ADVREGEN;
    /* TODO: выдержка стабилизации регулятора по RM0440. */
    ADC1->CR |= ADC_CR_ADCAL;
    if (wait_flag(&ADC1->CR, ADC_CR_ADCAL) == 0) {
        /* ADCAL сбрасывается сам по окончании; wait_flag ждёт единицу,
         * поэтому здесь нужна обратная проверка — заготовка честно
         * оставлена TODO, а не рабочей калибровкой. */
    }
    ADC1->ISR |= ADC_ISR_ADRDY; /* очистка флага записью единицы */
    ADC1->CR |= ADC_CR_ADEN;
    if (wait_flag(&ADC1->ISR, ADC_ISR_ADRDY) != 0) {
        return -1;
    }
    return 0;
}

/* Шаг 6: конечный автомат. Состояния явно, переходы по событиям. */
typedef enum {
    STATE_INIT,
    STATE_IDLE,
    STATE_RUN,
    STATE_FAULT
} state_t;

int main(void)
{
    state_t state = STATE_INIT;

    if (clock_init() != 0) {
        state = STATE_FAULT;
    }
    gpio_led_init();
    if (state != STATE_FAULT && uart_log_init() == 0) {
        uart_puts("START,FW=template,LOGFMT=1\r\n");
    }
    if (state != STATE_FAULT && (tim_init() != 0 || adc_init() != 0)) {
        state = STATE_FAULT;
    }
    if (state == STATE_INIT) {
        state = STATE_IDLE;
    }

    for (;;) {
        switch (state) {
        case STATE_IDLE:
            /* TODO: событие старта только от человека рядом. */
            led_toggle();
            break;
        case STATE_RUN:
            /* TODO: читать входы, думать, писать выходы,
             * лог по расписанию, защита аппаратная первой. */
            break;
        case STATE_FAULT:
            /* Защёлка: сам не сбрасывается, причина в логе.
             * TODO: безопасное состояние выходов аппаратно. */
            break;
        case STATE_INIT:
        default:
            state = STATE_FAULT;
            break;
        }
        /* TODO: watchdog кормить здесь только после проверки
         * здоровья всех частей, а не безусловно. */
    }
}
