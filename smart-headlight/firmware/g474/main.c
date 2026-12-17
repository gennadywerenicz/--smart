/* STM32G474: сервоконтроллер следящей фары, регистры, без HAL.
 * Pi шлёт абсолютную цель: "T <seq> <x_mdeg> <y_mdeg> <led>*<CRC8 hex>\n"
 * CRC8 (poly 0x07) считается по байтам до '*'.
 * G474: лимиты углов, slew-rate, watchdog связи, управление лучом.
 * Нет валидных команд COMM_TIMEOUT_MS -> луч выключен, серво плавно в центр.
 * Основной белый свет системой не управляется. */
#include "stm32g474xx.h"
#include "board_config.h"
#include <stdint.h>
#include <string.h>

static volatile uint32_t g_tick_ms;
static volatile uint8_t  g_line_ready;
static char g_line[48];
static char g_rx[48];
static uint8_t g_rx_len;

static int32_t target_x_mdeg, target_y_mdeg;
static int32_t current_x_mdeg, current_y_mdeg;
static uint8_t beam_requested;
static uint32_t last_valid_cmd_ms;
static uint32_t last_seq;
static uint8_t have_seq;

static int32_t clamp_i32(int32_t v, int32_t lo, int32_t hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

static uint8_t crc8(const char *s, uint32_t n)
{
    uint8_t crc = 0;
    for (uint32_t i = 0; i < n; i++) {
        crc ^= (uint8_t)s[i];
        for (int b = 0; b < 8; b++)
            crc = (crc & 0x80u) ? (uint8_t)((crc << 1) ^ 0x07u) : (uint8_t)(crc << 1);
    }
    return crc;
}

static void gpio_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    /* PA6 луч, PA7 ИК, PA5 статус: сначала низкий уровень, потом выход. */
    GPIOA->BSRR = GPIO_BSRR_BR5 | GPIO_BSRR_BR6 | GPIO_BSRR_BR7;
    GPIOA->MODER &= ~(GPIO_MODER_MODE0 | GPIO_MODER_MODE1 | GPIO_MODER_MODE2 |
                      GPIO_MODER_MODE3 | GPIO_MODER_MODE5 | GPIO_MODER_MODE6 |
                      GPIO_MODER_MODE7);
    GPIOA->MODER |= (2u << GPIO_MODER_MODE0_Pos) | (2u << GPIO_MODER_MODE1_Pos) |
                    (2u << GPIO_MODER_MODE2_Pos) | (2u << GPIO_MODER_MODE3_Pos) |
                    (1u << GPIO_MODER_MODE5_Pos) | (1u << GPIO_MODER_MODE6_Pos) |
                    (1u << GPIO_MODER_MODE7_Pos);
    GPIOA->AFR[0] &= ~(0xFu << 0) & ~(0xFu << 4) & ~(0xFu << 8) & ~(0xFu << 12);
    GPIOA->AFR[0] |= (1u << 0) | (1u << 4) | (7u << 8) | (7u << 12); /* TIM2, TIM2, USART2, USART2 */
    GPIOA->OSPEEDR |= (1u << GPIO_OSPEEDR_OSPEED0_Pos) | (1u << GPIO_OSPEEDR_OSPEED1_Pos);
}

static void tim2_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    TIM2->PSC = 15;              /* 16 МГц / 16 = 1 МГц, тик 1 мкс */
    TIM2->ARR = 19999;           /* 20 мс, 50 Гц */
    TIM2->CCR1 = SERVO_CENTER_US;
    TIM2->CCR2 = SERVO_CENTER_US;
    TIM2->CCMR1 = (6u << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE |
                  (6u << TIM_CCMR1_OC2M_Pos) | TIM_CCMR1_OC2PE;
    TIM2->CCER = TIM_CCER_CC1E | TIM_CCER_CC2E;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CR1 = TIM_CR1_CEN | TIM_CR1_ARPE;
}

static void usart2_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_USART2EN;
    USART2->BRR = (SYSCLK_HZ + UART_BAUD / 2u) / UART_BAUD; /* 139 при 16 МГц */
    USART2->CR1 = USART_CR1_TE | USART_CR1_RE | USART_CR1_RXNEIE | USART_CR1_UE;
    NVIC_SetPriority(USART2_IRQn, 2);
    NVIC_EnableIRQ(USART2_IRQn);
}

static void uart_send(const char *s)
{
    while (*s) {
        while (!(USART2->ISR & USART_ISR_TXE)) { }
        USART2->TDR = (uint8_t)*s++;
    }
}

static uint32_t angle_to_us(int32_t mdeg)
{
    int32_t us = SERVO_CENTER_US + (mdeg / 1000) * SERVO_US_PER_DEG_X100 / 100 +
                 ((mdeg % 1000) * SERVO_US_PER_DEG_X100) / 100000;
    return (uint32_t)clamp_i32(us, SERVO_MIN_US, SERVO_MAX_US);
}

static void servo_apply(void)
{
    TIM2->CCR1 = angle_to_us(current_x_mdeg);
    TIM2->CCR2 = angle_to_us(current_y_mdeg);
}

static void beam_set(uint8_t on)
{
    GPIOA->BSRR = on ? GPIO_BSRR_BS6 : GPIO_BSRR_BR6;
}

static void ir_set(uint8_t on)
{
    GPIOA->BSRR = on ? GPIO_BSRR_BS7 : GPIO_BSRR_BR7;
}

/* Строгий парсинг целых чисел, без atof. Возвращает 1 при успехе. */
static int parse_i32(const char **p, int32_t *out)
{
    const char *s = *p;
    int neg = 0;
    if (*s == '-') { neg = 1; s++; }
    if (*s < '0' || *s > '9') return 0;
    int32_t v = 0;
    while (*s >= '0' && *s <= '9') {
        v = v * 10 + (*s - '0');
        if (v > 1000000) return 0;
        s++;
    }
    *out = neg ? -v : v;
    *p = s;
    return 1;
}

static int hex2(const char *s, uint8_t *out)
{
    uint8_t v = 0;
    for (int i = 0; i < 2; i++) {
        char c = s[i];
        v = (uint8_t)(v << 4);
        if (c >= '0' && c <= '9') v |= (uint8_t)(c - '0');
        else if (c >= 'A' && c <= 'F') v |= (uint8_t)(c - 'A' + 10);
        else if (c >= 'a' && c <= 'f') v |= (uint8_t)(c - 'a' + 10);
        else return 0;
    }
    *out = v;
    return 1;
}

static void handle_line(char *line)
{
    char *star = strchr(line, '*');
    if (!star || star[3] != '\0') { uart_send("ERR\n"); return; }
    uint8_t want;
    if (!hex2(star + 1, &want) || crc8(line, (uint32_t)(star - line)) != want) {
        uart_send("ERR\n");
        return;
    }
    *star = '\0';
    const char *p = line;
    int32_t seq, x, y, led;
    if (p[0] != 'T' || p[1] != ' ') { uart_send("ERR\n"); return; }
    p += 2;
    if (!parse_i32(&p, &seq) || *p++ != ' ' ||
        !parse_i32(&p, &x) || *p++ != ' ' ||
        !parse_i32(&p, &y) || *p++ != ' ' ||
        !parse_i32(&p, &led) || *p != '\0' ||
        seq < 0 || (led != 0 && led != 1)) {
        uart_send("ERR\n");
        return;
    }
    if (have_seq && (uint32_t)seq == last_seq) return; /* дубль, не освежать watchdog */
    have_seq = 1;
    last_seq = (uint32_t)seq;
    target_x_mdeg = clamp_i32(x, SERVO_X_MIN_MDEG, SERVO_X_MAX_MDEG);
    target_y_mdeg = clamp_i32(y, SERVO_Y_MIN_MDEG, SERVO_Y_MAX_MDEG);
    beam_requested = (uint8_t)led;
    last_valid_cmd_ms = g_tick_ms;
    uart_send("OK\n");
}

void USART2_IRQHandler(void)
{
    uint32_t isr = USART2->ISR;
    if (isr & (USART_ISR_ORE | USART_ISR_FE | USART_ISR_NE | USART_ISR_PE)) {
        USART2->ICR = USART_ICR_ORECF | USART_ICR_FECF | USART_ICR_NECF | USART_ICR_PECF;
        g_rx_len = 0; /* битая строка не должна стать командой */
    }
    if (isr & USART_ISR_RXNE) {
        char c = (char)USART2->RDR;
        if (c == '\n') {
            if (!g_line_ready && g_rx_len > 0) {
                memcpy(g_line, g_rx, g_rx_len);
                g_line[g_rx_len] = '\0';
                g_line_ready = 1;
            }
            g_rx_len = 0;
        } else if (c != '\r') {
            if (g_rx_len < sizeof(g_rx) - 1) g_rx[g_rx_len++] = c;
            else g_rx_len = 0; /* переполнение: сброс строки */
        }
    }
}

void SysTick_Handler(void)
{
    g_tick_ms++;
}

static void iwdg_init(void)
{
    /* Номинально около 1 с при LSI 32 кГц; разброс LSI большой,
     * точный таймаут связи делает программный watchdog выше. */
    IWDG->KR = 0x5555u;
    IWDG->PR = 4;                /* /64 */
    IWDG->RLR = 500;
    while (IWDG->SR & (IWDG_SR_PVU | IWDG_SR_RVU)) { }
    IWDG->KR = 0xCCCCu;
    IWDG->KR = 0xAAAAu;
}

int main(void)
{
    gpio_init();
    beam_set(0);
    ir_set(0);
    tim2_init();
    usart2_init();
    SysTick_Config(SYSCLK_HZ / 1000u);
    iwdg_init();
    servo_apply();
    uart_send("G474 READY\n");

    uint32_t last_step_ms = 0;
    for (;;) {
        IWDG->KR = 0xAAAAu; /* кормим только из живого главного цикла */

        if (g_line_ready) {
            char line[48];
            __disable_irq();
            memcpy(line, g_line, sizeof(line));
            g_line_ready = 0;
            __enable_irq();
            handle_line(line);
        }

        uint32_t now = g_tick_ms;
        uint8_t fresh = have_seq && (now - last_valid_cmd_ms <= COMM_TIMEOUT_MS);
        if (!fresh) {
            beam_requested = 0;
            target_x_mdeg = 0;
            target_y_mdeg = 0;
        }
        beam_set(fresh && beam_requested);
        ir_set(fresh); /* ИК только при живом Pi, отказ гасит оба */

        if (now != last_step_ms) {
            uint32_t dt = now - last_step_ms;
            last_step_ms = now;
            int32_t step = (int32_t)(SLEW_MDEG_PER_SEC * (int32_t)dt / 1000);
            if (step < 1) step = 1;
            current_x_mdeg += clamp_i32(target_x_mdeg - current_x_mdeg, -step, step);
            current_y_mdeg += clamp_i32(target_y_mdeg - current_y_mdeg, -step, step);
            servo_apply();
            if ((now % 500u) == 0u)
                GPIOA->ODR ^= GPIO_ODR_OD5; /* статус: цикл жив */
        }
    }
}
