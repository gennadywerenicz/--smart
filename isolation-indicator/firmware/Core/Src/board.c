#include "board.h"
#include "config.h"

/* Регистры STM32G0 (RM0444). Адреса и биты выписаны явно, чтобы проект
 * не зависел от HAL/CMSIS и собирался голым компилятором. */
#define REG32(a) (*(volatile uint32_t *)(a))
#define RCC_BASE    0x40021000UL
#define RCC_IOPENR  REG32(RCC_BASE + 0x34)
#define RCC_APBENR1 REG32(RCC_BASE + 0x3C)
#define RCC_APBENR2 REG32(RCC_BASE + 0x40)
#define GPIOA_BASE  0x50000000UL
#define GPIOB_BASE  0x50000400UL
#define GPIO_MODER(b)  REG32((b) + 0x00)
#define GPIO_OTYPER(b) REG32((b) + 0x04)
#define GPIO_OSPEEDR(b) REG32((b) + 0x08)
#define GPIO_PUPDR(b)  REG32((b) + 0x0C)
#define GPIO_BSRR(b)   REG32((b) + 0x18)
#define GPIO_AFRL(b)   REG32((b) + 0x20)
#define ADC_BASE    0x40012400UL
#define ADC_ISR     REG32(ADC_BASE + 0x00)
#define ADC_CR      REG32(ADC_BASE + 0x08)
#define ADC_CFGR1   REG32(ADC_BASE + 0x0C)
#define ADC_SMPR    REG32(ADC_BASE + 0x14)
#define ADC_CHSELR  REG32(ADC_BASE + 0x28)
#define ADC_DR      REG32(ADC_BASE + 0x40)
#define ADC_CCR     REG32(ADC_BASE + 0x308)
#define USART2_BASE 0x40004400UL
#define USART_CR1   REG32(USART2_BASE + 0x00)
#define USART_BRR   REG32(USART2_BASE + 0x0C)
#define USART_ISR   REG32(USART2_BASE + 0x1C)
#define USART_TDR   REG32(USART2_BASE + 0x28)
#define IWDG_BASE   0x40003000UL
#define IWDG_KR     REG32(IWDG_BASE + 0x00)
#define IWDG_PR     REG32(IWDG_BASE + 0x04)
#define IWDG_RLR    REG32(IWDG_BASE + 0x08)
#define SYST_CSR    REG32(0xE000E010UL)
#define SYST_RVR    REG32(0xE000E014UL)
#define SYST_CVR    REG32(0xE000E018UL)

static volatile uint32_t g_ms;
void SysTick_Handler(void) { g_ms++; }
uint32_t board_millis(void) { return g_ms; }

void board_init(void)
{
    /* Такт по умолчанию HSI16 = 16 МГц, PLL не нужен: задача медленная,
     * а чем проще тактирование, тем дубовее прибор. */
    RCC_IOPENR |= (1u << 0) | (1u << 1);          /* GPIOA, GPIOB */
    RCC_APBENR1 |= (1u << 17);                    /* USART2 */
    RCC_APBENR2 |= (1u << 20);                    /* ADC */

    /* PA0, PA1 — входы делителей; PA3 — контроль опоры; PA2 — USART2 TX (AF1) */
    GPIO_MODER(GPIOA_BASE) &= ~((3u << 0) | (3u << 2) | (3u << 4) | (3u << 6));
    GPIO_MODER(GPIOA_BASE) |=  (3u << 0) | (3u << 2) | (2u << 4) | (3u << 6);
    GPIO_AFRL(GPIOA_BASE)  &= ~(0xFu << 8);
    GPIO_AFRL(GPIOA_BASE)  |=  (1u << 8);
    GPIO_PUPDR(GPIOA_BASE) &= ~((3u << 0) | (3u << 2) | (3u << 6)); /* без подтяжек на АЦП */

    /* PB0..PB5 — выходы: 5 светодиодов шкалы + пищалка */
    for (int p = 0; p <= 5; p++) {
        GPIO_MODER(GPIOB_BASE) &= ~(3u << (2 * p));
        GPIO_MODER(GPIOB_BASE) |=  (1u << (2 * p));
    }
    GPIO_BSRR(GPIOB_BASE) = 0x3Fu << 16;          /* всё выключено */

    /* ADC: калибровка, долгое время выборки (источник высокоомный!),
     * делитель такта PCLK/4. */
    ADC_CR = 0;
    ADC_CR |= (1u << 31);                          /* ADCAL */
    while (ADC_CR & (1u << 31)) { }
    ADC_CCR = (2u << 18) | (1u << 22);             /* CKMODE=PCLK/4, VREFEN */
    ADC_SMPR = 7u;                                 /* 160.5 тактов выборки */
    ADC_CFGR1 = 0;                                 /* одиночные преобразования */
    ADC_ISR = (1u << 0);
    ADC_CR |= (1u << 0);                           /* ADEN */
    while (!(ADC_ISR & (1u << 0))) { }             /* ADRDY */

    /* USART2 115200 от 16 МГц */
    USART_BRR = 16000000u / CFG_UART_BAUD;
    USART_CR1 = (1u << 0) | (1u << 3);             /* UE | TE */

    /* IWDG ~2 с: зависшая прошивка перезапускается, а не показывает
     * вечный зелёный. Ключи по RM0444. */
    IWDG_KR = 0x5555; IWDG_PR = 4; IWDG_RLR = 1249; /* LSI 32кГц/64, ~2.5с */
    IWDG_KR = 0xCCCC; IWDG_KR = 0xAAAA;

    SYST_RVR = 16000 - 1; SYST_CVR = 0; SYST_CSR = 7; /* 1 мс */
}

bool board_adc_read(uint8_t channel, uint16_t *raw)
{
    ADC_CHSELR = (1u << channel);
    ADC_ISR = (1u << 2);                           /* сброс EOC */
    ADC_CR |= (1u << 2);                           /* ADSTART */
    uint32_t t0 = g_ms;
    while (!(ADC_ISR & (1u << 2))) {
        if (g_ms - t0 > 10) return false;          /* таймаут = авария канала */
    }
    *raw = (uint16_t)ADC_DR;
    return true;
}

bool board_adc_selftest(void)
{
    uint16_t raw;
    /* VREFINT: канал 13 на STM32G0, ~1.212 В => код около 1500 при 3.3 В.
     * Широкий допуск: ловим мёртвый АЦП/опору, а не калибруем. */
    if (!board_adc_read(13, &raw)) return false;
    return raw > 1200 && raw < 1800;
}

void board_led(uint8_t pin, bool on)
{
    GPIO_BSRR(GPIOB_BASE) = on ? (1u << pin) : (1u << (pin + 16));
}
void board_buzzer(bool on) { board_led(CFG_BUZZER_PIN, on); }

void board_uart_write(const char *s)
{
    while (*s) {
        uint32_t t0 = g_ms;
        while (!(USART_ISR & (1u << 7))) {         /* TXE */
            if (g_ms - t0 > 50) return;            /* UART мёртв — не вешаем прибор */
        }
        USART_TDR = (uint8_t)*s++;
    }
}

void board_watchdog_feed(void) { IWDG_KR = 0xAAAA; }

/* Компилятор вправе вызвать memset/memcpy даже без libc — даём свои. */
void *memset(void *dst, int c, unsigned int n)
{
    unsigned char *d = dst;
    while (n--) *d++ = (unsigned char)c;
    return dst;
}
void *memcpy(void *dst, const void *src, unsigned int n)
{
    unsigned char *d = dst; const unsigned char *s = src;
    while (n--) *d++ = *s++;
    return dst;
}
