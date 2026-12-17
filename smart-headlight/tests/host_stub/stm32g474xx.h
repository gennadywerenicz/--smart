/* Минимальная заглушка только для хостовой проверки синтаксиса main.c.
 * Настоящая сборка - с CMSIS заголовками STM32G4 и arm-none-eabi-gcc. */
#ifndef STM32G474XX_STUB_H
#define STM32G474XX_STUB_H
#include <stdint.h>

typedef struct { volatile uint32_t MODER, OTYPER, OSPEEDR, PUPDR, IDR, ODR, BSRR, LCKR, AFR[2]; } GPIO_TypeDef;
typedef struct { volatile uint32_t CR, CFGR, CIR, APB2RSTR, APB1RSTR1, APB1RSTR2, AHB1ENR, AHB2ENR, AHB3ENR, APB1ENR1, APB1ENR2, APB2ENR; } RCC_TypeDef;
typedef struct { volatile uint32_t CR1, CR2, SMCR, DIER, SR, EGR, CCMR1, CCMR2, CCER, CNT, PSC, ARR, RCR, CCR1, CCR2, CCR3, CCR4; } TIM_TypeDef;
typedef struct { volatile uint32_t CR1, CR2, CR3, BRR, GTPR, RTOR, RQR, ISR, ICR, RDR, TDR; } USART_TypeDef;
typedef struct { volatile uint32_t KR, PR, RLR, SR, WINR; } IWDG_TypeDef;

static GPIO_TypeDef gpioa_stub;
static RCC_TypeDef rcc_stub;
static TIM_TypeDef tim2_stub;
static USART_TypeDef usart2_stub;
static IWDG_TypeDef iwdg_stub;
#define GPIOA (&gpioa_stub)
#define RCC (&rcc_stub)
#define TIM2 (&tim2_stub)
#define USART2 (&usart2_stub)
#define IWDG (&iwdg_stub)

#define RCC_AHB2ENR_GPIOAEN (1u << 0)
#define RCC_APB1ENR1_TIM2EN (1u << 0)
#define RCC_APB1ENR1_USART2EN (1u << 17)
#define GPIO_MODER_MODE0 (3u << 0)
#define GPIO_MODER_MODE1 (3u << 2)
#define GPIO_MODER_MODE2 (3u << 4)
#define GPIO_MODER_MODE3 (3u << 6)
#define GPIO_MODER_MODE5 (3u << 10)
#define GPIO_MODER_MODE6 (3u << 12)
#define GPIO_MODER_MODE7 (3u << 14)
#define GPIO_MODER_MODE0_Pos 0
#define GPIO_MODER_MODE1_Pos 2
#define GPIO_MODER_MODE2_Pos 4
#define GPIO_MODER_MODE3_Pos 6
#define GPIO_MODER_MODE5_Pos 10
#define GPIO_MODER_MODE6_Pos 12
#define GPIO_MODER_MODE7_Pos 14
#define GPIO_OSPEEDR_OSPEED0_Pos 0
#define GPIO_OSPEEDR_OSPEED1_Pos 2
#define GPIO_BSRR_BS6 (1u << 6)
#define GPIO_BSRR_BR5 (1u << 21)
#define GPIO_BSRR_BR6 (1u << 22)
#define GPIO_BSRR_BS7 (1u << 7)
#define GPIO_BSRR_BR7 (1u << 23)
#define GPIO_ODR_OD5 (1u << 5)
#define TIM_CCMR1_OC1M_Pos 4
#define TIM_CCMR1_OC1PE (1u << 3)
#define TIM_CCMR1_OC2M_Pos 12
#define TIM_CCMR1_OC2PE (1u << 11)
#define TIM_CCER_CC1E (1u << 0)
#define TIM_CCER_CC2E (1u << 4)
#define TIM_EGR_UG (1u << 0)
#define TIM_CR1_CEN (1u << 0)
#define TIM_CR1_ARPE (1u << 7)
#define USART_CR1_TE (1u << 3)
#define USART_CR1_RE (1u << 2)
#define USART_CR1_RXNEIE (1u << 5)
#define USART_CR1_UE (1u << 0)
#define USART_ISR_TXE (1u << 7)
#define USART_ISR_RXNE (1u << 5)
#define USART_ISR_ORE (1u << 3)
#define USART_ISR_FE (1u << 1)
#define USART_ISR_NE (1u << 2)
#define USART_ISR_PE (1u << 0)
#define USART_ICR_ORECF (1u << 3)
#define USART_ICR_FECF (1u << 1)
#define USART_ICR_NECF (1u << 2)
#define USART_ICR_PECF (1u << 0)
#define IWDG_SR_PVU (1u << 0)
#define IWDG_SR_RVU (1u << 1)
#define USART2_IRQn 38
static inline void NVIC_SetPriority(int n, uint32_t p) { (void)n; (void)p; }
static inline void NVIC_EnableIRQ(int n) { (void)n; }
static inline uint32_t SysTick_Config(uint32_t n) { (void)n; return 0; }
static inline void __disable_irq(void) { }
static inline void __enable_irq(void) { }
#endif
