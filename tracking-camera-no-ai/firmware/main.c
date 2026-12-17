/* Следящая камера без ИИ на STM32G474, регистры, без HAL.
 * Кадр 160x120 RGB565 -> трекер цветного пятна -> Калман + P -> серво.
 * Потеря цели: держать позицию, потом плавно в центр.
 * Камера не настроена/не отвечает: голова в центре, лог честно пишет
 * причину, устройство не делает вид, что следит. */
#include "stm32g474xx.h"
#include "board_config.h"
#include "blob_tracker.h"
#include "camera_ov7670_fifo.h"
#include "control.h"

#include <stdint.h>
#include <string.h>

static volatile uint32_t g_tick_ms;
static uint16_t s_frame[CAM_W * CAM_H]; /* 38400 байт */

static int32_t clamp_i32(int32_t v, int32_t lo, int32_t hi)
{
    return v < lo ? lo : (v > hi ? hi : v);
}

/* HSI16 -> PLL 170 МГц. Порядок важен: voltage scaling и flash latency
 * ДО подъёма частоты, иначе чип глючит на высокой частоте.
 * PLL: вход 16 МГц, M=4 -> 4 МГц, N=85 -> 340 МГц, R=2 -> 170 МГц. */
static void clock_init(void)
{
    RCC->CR |= RCC_CR_HSION;
    while (!(RCC->CR & RCC_CR_HSIRDY)) { }

    RCC->APB1ENR1 |= RCC_APB1ENR1_PWREN;
    PWR->CR1 = (PWR->CR1 & ~PWR_CR1_VOS) | PWR_CR1_VOS_0; /* range 1 */
    while (PWR->SR2 & PWR_SR2_VOSF) { }

    FLASH->ACR = (FLASH->ACR & ~FLASH_ACR_LATENCY) | FLASH_ACR_LATENCY_4WS;
    while ((FLASH->ACR & FLASH_ACR_LATENCY) != FLASH_ACR_LATENCY_4WS) { }

    RCC->PLLCFGR = (4u << RCC_PLLCFGR_PLLM_Pos) |
                   (85u << RCC_PLLCFGR_PLLN_Pos) |
                   (0u << RCC_PLLCFGR_PLLR_Pos) | /* R=2 кодируется нулём */
                   RCC_PLLCFGR_PLLSRC_HSI |
                   RCC_PLLCFGR_PLLREN;
    RCC->CR |= RCC_CR_PLLON;
    while (!(RCC->CR & RCC_CR_PLLRDY)) { }

    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_SW) | RCC_CFGR_SW_PLL;
    while ((RCC->CFGR & RCC_CFGR_SWS) != RCC_CFGR_SWS_PLL) { }
}

static void gpio_servo_uart_init(void)
{
    RCC->AHB2ENR |= RCC_AHB2ENR_GPIOAEN;
    GPIOA->BSRR = GPIO_BSRR_BR5; /* статус низкий до перевода в выход */
    GPIOA->MODER &= ~(GPIO_MODER_MODE0 | GPIO_MODER_MODE1 | GPIO_MODER_MODE2 |
                      GPIO_MODER_MODE3 | GPIO_MODER_MODE5);
    GPIOA->MODER |= (2u << GPIO_MODER_MODE0_Pos) | (2u << GPIO_MODER_MODE1_Pos) |
                    (2u << GPIO_MODER_MODE2_Pos) | (2u << GPIO_MODER_MODE3_Pos) |
                    (1u << GPIO_MODER_MODE5_Pos);
    GPIOA->AFR[0] &= ~((0xFu << 0) | (0xFu << 4) | (0xFu << 8) | (0xFu << 12));
    GPIOA->AFR[0] |= (1u << 0) | (1u << 4) | (7u << 8) | (7u << 12);
}

static void tim2_servo_init(void)
{
    RCC->APB1ENR1 |= RCC_APB1ENR1_TIM2EN;
    TIM2->PSC = 169;      /* 170 МГц / 170 = 1 МГц, тик 1 мкс */
    TIM2->ARR = 19999;    /* 20 мс, 50 Гц */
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
    USART2->BRR = (SYSCLK_HZ + UART_BAUD / 2u) / UART_BAUD; /* 1476 */
    USART2->CR1 = USART_CR1_TE | USART_CR1_UE;
}

static void uart_send(const char *s)
{
    while (*s) {
        while (!(USART2->ISR & USART_ISR_TXE)) { }
        USART2->TDR = (uint8_t)*s++;
    }
}

static void uart_send_i32(int32_t v)
{
    char buf[12];
    int n = 0;
    if (v < 0) {
        uart_send("-");
        v = -v;
    }
    if (v == 0)
        buf[n++] = '0';
    char rev[10];
    int r = 0;
    while (v > 0) {
        rev[r++] = (char)('0' + v % 10);
        v /= 10;
    }
    while (r > 0)
        buf[n++] = rev[--r];
    buf[n] = '\0';
    uart_send(buf);
}

static uint32_t angle_to_us(int32_t mdeg)
{
    int32_t us = SERVO_CENTER_US + (mdeg / 1000) * SERVO_US_PER_DEG_X100 / 100 +
                 ((mdeg % 1000) * SERVO_US_PER_DEG_X100) / 100000;
    return (uint32_t)clamp_i32(us, SERVO_MIN_US, SERVO_MAX_US);
}

void SysTick_Handler(void)
{
    g_tick_ms++;
}

static void iwdg_init(void)
{
    /* Номинально около 1 с при LSI 32 кГц, разброс LSI большой.
     * Захват кадра с таймаутами короче этого; кормим из главного цикла. */
    IWDG->KR = 0x5555u;
    IWDG->PR = 4;
    IWDG->RLR = 500;
    while (IWDG->SR & (IWDG_SR_PVU | IWDG_SR_RVU)) { }
    IWDG->KR = 0xCCCCu;
    IWDG->KR = 0xAAAAu;
}

int main(void)
{
    clock_init();
    gpio_servo_uart_init();
    tim2_servo_init();
    usart2_init();
    SysTick_Config(SYSCLK_HZ / 1000u);
    iwdg_init();
    uart_send("tracking-camera-no-ai start\n");

    bool cam_ok = camera_init();
    if (!cam_ok)
        uart_send("CAMERA NOT READY: fill SCCB table / check module\n");

    /* Пороги красного пятна: калибровать на стенде под свой свет и
     * объект, см. docs/WIRING-CALIBRATION-TESTS.md. */
    TrackerConfig tcfg = {
        .r_min = 90,
        .margin = 35,
        .step = 2,
        .min_area_acquire = 25, /* отсчёты сетки 80x60, не пиксели */
        .min_area_keep = 12,
        .max_area = 0,
        .acquire_frames = 2,
        .lost_frames = 5,
        .gate_radius_px = 60,
    };
    BlobTracker tracker;
    tracker_init(&tracker, &tcfg);
    TrackControl control;
    control_init(&control);

    int32_t cur_pan = 0, cur_tilt = 0;
    uint32_t last_frame_ms = g_tick_ms;
    uint32_t last_step_ms = g_tick_ms;
    uint32_t frame_count = 0;

    for (;;) {
        IWDG->KR = 0xAAAAu;

        if (cam_ok && camera_capture(s_frame)) {
            uint32_t now = g_tick_ms;
            float dt = (now - last_frame_ms) / 1000.0f;
            last_frame_ms = now;
            frame_count++;

            TrackResult res;
            if (tracker_process(&tracker, s_frame, CAM_W, CAM_H, &res) &&
                res.found && res.state == TRACKER_TRACKING) {
                control_update(&control, res.cx, res.cy, CAM_W, CAM_H,
                               CAMERA_FOV_X_DEG, dt, now);
                GPIOA->BSRR = GPIO_BSRR_BS5; /* цель захвачена */
                if ((frame_count % 10u) == 0u) {
                    uart_send("TRACK cx=");
                    uart_send_i32((int32_t)res.cx);
                    uart_send(" cy=");
                    uart_send_i32((int32_t)res.cy);
                    uart_send(" area=");
                    uart_send_i32(res.area_grid);
                    uart_send(" pan=");
                    uart_send_i32(control.pan_mdeg / 1000);
                    uart_send(" tilt=");
                    uart_send_i32(control.tilt_mdeg / 1000);
                    uart_send("\n");
                }
            } else {
                control_no_target(&control, now);
                GPIOA->BSRR = GPIO_BSRR_BR5;
            }
        } else {
            /* Нет камеры или нет кадра: голова в центр, статус мигает. */
            control_no_target(&control, g_tick_ms);
            if ((g_tick_ms % 1000u) < 500u)
                GPIOA->BSRR = GPIO_BSRR_BS5;
            else
                GPIOA->BSRR = GPIO_BSRR_BR5;
            if (!cam_ok) {
                /* Периодически пробуем камеру снова: модуль могли
                 * подключить после включения. */
                static uint32_t last_try_ms;
                if (g_tick_ms - last_try_ms > 2000u) {
                    last_try_ms = g_tick_ms;
                    cam_ok = camera_init();
                    if (cam_ok)
                        uart_send("CAMERA OK\n");
                }
            }
        }

        /* Slew-rate: голова едет к цели с ограниченной скоростью,
         * а не прыгает на каждый кадр. */
        uint32_t now = g_tick_ms;
        if (now != last_step_ms) {
            uint32_t dt_ms = now - last_step_ms;
            last_step_ms = now;
            int32_t step = (int32_t)(SLEW_MDEG_PER_SEC * (int32_t)dt_ms / 1000);
            if (step < 1)
                step = 1;
            cur_pan += clamp_i32(control.pan_mdeg - cur_pan, -step, step);
            cur_tilt += clamp_i32(control.tilt_mdeg - cur_tilt, -step, step);
            TIM2->CCR1 = angle_to_us(cur_pan);
            TIM2->CCR2 = angle_to_us(cur_tilt);
        }
    }
}
