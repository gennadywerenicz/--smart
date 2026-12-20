/* SWO/ITM printf и замер времени DWT CYCCNT на STM32G474.
 * Идея: Геннадий Веренич · Реализация: Muse
 * Регистры через CMSIS-имена, без HAL. Аппаратного теста не было.
 *
 * ITM включается отладчиком (OpenOCD: tpiu config + itm port 0 on).
 * Без отладчика swo_putc молча ничего не делает: проверки флагов
 * обязательны, иначе запись в порт без зонда может ждать вечно
 * и плата зависнет на первом printf.
 */
#include "stm32g474xx.h"   /* CMSIS: имена регистров проверит компилятор */
#include <stdint.h>

void swo_putc(char c)
{
    if ((CoreDebug->DEMCR & CoreDebug_DEMCR_TRCENA_Msk) && /* трассировка включена */
        (ITM->TCR & ITM_TCR_ITMENA_Msk) &&                 /* ITM включён */
        (ITM->TER & 1u)) {                                 /* стимул-порт 0 разрешён */
        while (ITM->PORT[0].u32 == 0u) {                   /* ждать готовности порта */
        }
        ITM->PORT[0].u8 = (uint8_t)c;                      /* байт уходит по SWO (PB3) */
    }
}

void swo_puts(const char *s)
{
    while (*s != '\0') {
        swo_putc(*s++);
    }
}

/* Счётчик тактов DWT: замер времени куска кода с точностью до такта.
 * При ядре 170 МГц: 1700 тактов = 10 мкс. */
void dwt_cyccnt_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;  /* включить трассировку/DWT */
    DWT->CYCCNT = 0u;                                /* сбросить счётчик тактов */
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;             /* запустить счётчик */
}

uint32_t dwt_cyccnt_now(void)
{
    return DWT->CYCCNT;                              /* текущее число тактов */
}

/* Пример замера:
 *   dwt_cyccnt_init();
 *   uint32_t t0 = dwt_cyccnt_now();
 *   ... измеряемый код ...
 *   uint32_t dt = dwt_cyccnt_now() - t0;   // тактов; переполнение
 *                                          // 32 бит при 170 МГц — 25 с
 */
