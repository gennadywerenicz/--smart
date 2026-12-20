#ifndef STM32G4XX_HAL_H_STUB
#define STM32G4XX_HAL_H_STUB

/* Минимальная заглушка только для хостовой проверки синтаксиса.
 * Имена и сигнатуры сверены с локальным stm32g4xx_hal_flash.h;
 * в реальном проекте подключается настоящий HAL из CubeMX/пакета G4. */
#include <stdint.h>

typedef enum { HAL_OK = 0, HAL_ERROR = 1, HAL_BUSY = 2, HAL_TIMEOUT = 3 }
    HAL_StatusTypeDef;

#define FLASH_TYPEERASE_PAGES 0x00U
#define FLASH_BANK_1 0x00000001U
#define FLASH_BANK_2 0x00000002U
#define FLASH_TYPEPROGRAM_DOUBLEWORD 0x00U
#define FLASH_OPTR_DBANK 0x00400000UL

typedef struct {
    uint32_t TypeErase;
    uint32_t Banks;
    uint32_t Page;
    uint32_t NbPages;
} FLASH_EraseInitTypeDef;

typedef struct {
    volatile uint32_t OPTR;
} FLASH_TypeDef;
#define FLASH ((FLASH_TypeDef *)0x40022000UL)

HAL_StatusTypeDef HAL_FLASH_Unlock(void);
HAL_StatusTypeDef HAL_FLASH_Lock(void);
HAL_StatusTypeDef HAL_FLASHEx_Erase(FLASH_EraseInitTypeDef *erase,
                                    uint32_t *page_error);
HAL_StatusTypeDef HAL_FLASH_Program(uint32_t type, uint32_t address,
                                    uint64_t data);
void HAL_NVIC_SystemReset(void);
#define NVIC_SystemReset HAL_NVIC_SystemReset

typedef struct {
    volatile uint32_t CTRL;
    volatile uint32_t LOAD;
    volatile uint32_t VAL;
} SysTick_Type;
#define SysTick ((SysTick_Type *)0xE000E010UL)

typedef struct {
    volatile uint32_t VTOR;
} SCB_Type;
#define SCB ((SCB_Type *)0xE000ED00UL)

typedef struct {
    volatile uint32_t ICER[8];
    volatile uint32_t ICPR[8];
} NVIC_Type;
#define NVIC ((NVIC_Type *)0xE000E100UL)

HAL_StatusTypeDef HAL_Init(void);
HAL_StatusTypeDef HAL_DeInit(void);
HAL_StatusTypeDef HAL_RCC_DeInit(void);
uint32_t HAL_GetTick(void);

static inline void __disable_irq(void) {}
static inline void __set_MSP(uint32_t stack) { (void)stack; }
static inline void __DSB(void) {}
static inline void __ISB(void) {}

#endif
