/* OV7670 + FIFO AL422B: SCCB программным I2C, чтение FIFO по GPIO.
 * Пины и полярности - board_config.h. Порядок захвата и полярности
 * сверять со схемой конкретного модуля и datasheet AL422B. */
#include "camera_ov7670_fifo.h"
#include "board_config.h"
#include "stm32g474xx.h"

#include <stddef.h>

/* Таблица регистров OV7670: пары {регистр, значение}, конец - {0xFF, 0xFF}.
 * TODO(железо): заполнить под свой модуль. Нужно как минимум:
 * сброс, формат RGB565, размер 160x120 (QQVGA), порядок байт,
 * отключение зеркала/переворота под монтаж, а после калибровки порогов -
 * фиксация автоэкспозиции, автобаланса белого и автоусиления, иначе
 * пороги цвета поплывут за освещением.
 * Пока таблица пуста, camera_init возвращает false. */
static const uint8_t s_cam_regs[][2] = {
    {0xFF, 0xFF},
};

static void delay_us(uint32_t us)
{
    /* Грубая задержка на 170 МГц для SCCB и импульсов FIFO.
     * Точность здесь не нужна, нужны минимальные времена из datasheet. */
    volatile uint32_t n = us * 40u;
    while (n--)
        __NOP();
}

/* --- SCCB: программный I2C на PB6 (SIOC) / PB7 (SIOD), open-drain --- */

static void sccb_scl(int high)
{
    GPIOB->BSRR = high ? GPIO_BSRR_BS6 : GPIO_BSRR_BR6;
}

static void sccb_sda(int high)
{
    GPIOB->BSRR = high ? GPIO_BSRR_BS7 : GPIO_BSRR_BR7;
}

static int sccb_sda_read(void)
{
    return (GPIOB->IDR & GPIO_IDR_ID7) ? 1 : 0;
}

static void sccb_start(void)
{
    sccb_sda(1);
    sccb_scl(1);
    delay_us(5);
    sccb_sda(0);
    delay_us(5);
    sccb_scl(0);
}

static void sccb_stop(void)
{
    sccb_sda(0);
    delay_us(5);
    sccb_scl(1);
    delay_us(5);
    sccb_sda(1);
    delay_us(5);
}

/* Байт + ACK. true, если камера подтвердила. */
static bool sccb_write_byte(uint8_t byte)
{
    for (int i = 7; i >= 0; i--) {
        sccb_sda((byte >> i) & 1u);
        delay_us(5);
        sccb_scl(1);
        delay_us(5);
        sccb_scl(0);
    }
    sccb_sda(1); /* отпускаем линию под ACK */
    delay_us(5);
    sccb_scl(1);
    delay_us(5);
    int ack = !sccb_sda_read();
    sccb_scl(0);
    return ack != 0;
}

static bool sccb_write_reg(uint8_t reg, uint8_t value)
{
    sccb_start();
    bool ok = sccb_write_byte((uint8_t)(CAMERA_SCCB_ADDR << 1));
    ok = ok && sccb_write_byte(reg);
    ok = ok && sccb_write_byte(value);
    sccb_stop();
    return ok;
}

/* --- GPIO камеры и FIFO --- */

static void camera_gpio_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN | RCC_AHB2ENR_GPIOBEN |
                    RCC_AHB2ENR_GPIOCEN;

    /* PC0..PC7: входы D0..D7. */
    GPIOC->MODER &= ~(0xFFFFu);
    GPIOC->PUPDR &= ~(0xFFFFu);

    /* PA9 RCLK, PA10 RRST: выходы. PA8 XCLK: AF6 TIM1_CH1. */
    GPIOA->MODER &= ~(GPIO_MODER_MODE8 | GPIO_MODER_MODE9 | GPIO_MODER_MODE10);
    GPIOA->MODER |= (1u << GPIO_MODER_MODE9_Pos) | (1u << GPIO_MODER_MODE10_Pos);
#if CAMERA_XCLK_FROM_G474
    GPIOA->MODER |= (2u << GPIO_MODER_MODE8_Pos);
    GPIOA->AFR[1] &= ~(0xFu << 0);
    GPIOA->AFR[1] |= (6u << 0); /* PA8 AF6 = TIM1_CH1 */
    GPIOA->OSPEEDR |= (3u << GPIO_OSPEEDR_OSPEED8_Pos);
#endif
    GPIOA->OSPEEDR |= (3u << GPIO_OSPEEDR_OSPEED9_Pos) |
                      (3u << GPIO_OSPEEDR_OSPEED10_Pos);

    /* PB0 WRST, PB1 WEN, PB2 OE: выходы. PB3 VSYNC: вход.
     * PB6/PB7 SCCB: open-drain выход, подтяжки на модуле или внешние. */
    GPIOB->MODER &= ~(GPIO_MODER_MODE0 | GPIO_MODER_MODE1 | GPIO_MODER_MODE2 |
                      GPIO_MODER_MODE3 | GPIO_MODER_MODE6 | GPIO_MODER_MODE7);
    GPIOB->MODER |= (1u << GPIO_MODER_MODE0_Pos) | (1u << GPIO_MODER_MODE1_Pos) |
                    (1u << GPIO_MODER_MODE2_Pos) |
                    (1u << GPIO_MODER_MODE6_Pos) | (1u << GPIO_MODER_MODE7_Pos);
    GPIOB->OTYPER |= GPIO_OTYPER_OT6 | GPIO_OTYPER_OT7;
    GPIOB->BSRR = GPIO_BSRR_BS6 | GPIO_BSRR_BS7; /* SCCB в покое высокий */
}

#if CAMERA_XCLK_FROM_G474
static void xclk_init(void)
{
    RCC->APB2ENR |= RCC_APB2ENR_TIM1EN;
    uint32_t period = SYSCLK_HZ / CAMERA_XCLK_HZ; /* ~14 при 12 МГц */
    if (period < 2u)
        period = 2u;
    TIM1->PSC = 0;
    TIM1->ARR = period - 1u;
    TIM1->CCR1 = period / 2u;
    TIM1->CCMR1 = (6u << TIM_CCMR1_OC1M_Pos) | TIM_CCMR1_OC1PE;
    TIM1->CCER = TIM_CCER_CC1E;
    TIM1->BDTR = TIM_BDTR_MOE; /* без MOE выход TIM1 молчит */
    TIM1->EGR = TIM_EGR_UG;
    TIM1->CR1 = TIM_CR1_CEN | TIM_CR1_ARPE;
}
#endif

static void fifo_wen(int on)
{
#if FIFO_WEN_ACTIVE_HIGH
    GPIOB->BSRR = on ? GPIO_BSRR_BS1 : GPIO_BSRR_BR1;
#else
    GPIOB->BSRR = on ? GPIO_BSRR_BR1 : GPIO_BSRR_BS1;
#endif
}

static void fifo_oe(int on)
{
#if FIFO_OE_ACTIVE_LOW
    GPIOB->BSRR = on ? GPIO_BSRR_BR2 : GPIO_BSRR_BS2;
#else
    GPIOB->BSRR = on ? GPIO_BSRR_BS2 : GPIO_BSRR_BR2;
#endif
}

static int vsync_active(void)
{
    int level = (GPIOB->IDR & GPIO_IDR_ID3) ? 1 : 0;
#if FIFO_VSYNC_ACTIVE_HIGH
    return level;
#else
    return !level;
#endif
}

static void fifo_pulse_wrst(void)
{
    GPIOB->BSRR = GPIO_BSRR_BR0;
    delay_us(2);
    GPIOB->BSRR = GPIO_BSRR_BS0;
    delay_us(2);
}

static void fifo_pulse_rrst(void)
{
    GPIOA->BSRR = GPIO_BSRR_BR10;
    delay_us(2);
    GPIOA->BSRR = GPIO_BSRR_BS10;
    delay_us(2);
}

bool camera_init(void)
{
    camera_gpio_init();
#if CAMERA_XCLK_FROM_G474
    xclk_init();
#endif
    fifo_wen(0);
    fifo_oe(0);
    delay_us(1000); /* камере нужно время после подачи XCLK, см. datasheet */

    if (s_cam_regs[0][0] == 0xFFu)
        return false; /* таблица регистров не заполнена: честный отказ */

    for (size_t i = 0; s_cam_regs[i][0] != 0xFFu; i++) {
        if (!sccb_write_reg(s_cam_regs[i][0], s_cam_regs[i][1]))
            return false; /* камера не отвечает по SCCB */
        delay_us(100);
    }
    return true;
}

bool camera_capture(uint16_t *frame)
{
    if (frame == NULL)
        return false;

    /* Запись кадра в FIFO: сброс указателя записи, разрешить запись,
     * дождаться VSYNC (начало кадра), запретить запись на следующем
     * VSYNC - в FIFO лежит ровно один кадр. Таймауты: нет VSYNC -
     * камера не работает, не висим вечно. */
    fifo_pulse_wrst();
    fifo_wen(1);
    uint32_t timeout = 2000000u;
    while (vsync_active() && --timeout) { }
    if (!timeout) { fifo_wen(0); return false; }
    timeout = 2000000u;
    while (!vsync_active() && --timeout) { }
    if (!timeout) { fifo_wen(0); return false; }
    timeout = 2000000u;
    while (vsync_active() && --timeout) { }
    if (!timeout) { fifo_wen(0); return false; }
    timeout = 2000000u;
    while (!vsync_active() && --timeout) { }
    fifo_wen(0);
    if (!timeout)
        return false;

    /* Чтение: сброс указателя чтения, один RCLK, дальше байт на фронт.
     * Порядок байт RGB565 зависит от настройки камеры: если цвета
     * перепутаны, поменять сборку здесь или регистр камеры. */
    fifo_pulse_rrst();
    fifo_oe(1);
    GPIOA->BSRR = GPIO_BSRR_BS9;
    delay_us(1);
    GPIOA->BSRR = GPIO_BSRR_BR9;

    for (int i = 0; i < CAM_W * CAM_H; i++) {
        GPIOA->BSRR = GPIO_BSRR_BS9;
        uint8_t hi = (uint8_t)(GPIOC->IDR & 0xFFu);
        GPIOA->BSRR = GPIO_BSRR_BR9;
        GPIOA->BSRR = GPIO_BSRR_BS9;
        uint8_t lo = (uint8_t)(GPIOC->IDR & 0xFFu);
        GPIOA->BSRR = GPIO_BSRR_BR9;
        frame[i] = (uint16_t)(((uint16_t)hi << 8) | lo);
    }
    fifo_oe(0);
    return true;
}
