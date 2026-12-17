# 10. HAL → LL → регистры на примере ADC PA0

[← поиск STM32](09-poisk-stm32g474.md) · [к модулю](README.md) ·
[примеры](examples/README.md)

Задача: STM32G474, PA0 = ADC1_IN1, одиночное программное преобразование
regular group, polling. Это учебный переход между слоями, а не
универсальный драйвер ADC.

## HAL

HAL прячет последовательность в handle и init-структуры:

```c
HAL_ADCEx_Calibration_Start(&hadc1, ADC_SINGLE_ENDED);
HAL_ADC_Start(&hadc1);
HAL_ADC_PollForConversion(&hadc1, timeout_ms);
raw = HAL_ADC_GetValue(&hadc1);
```

Плюс: быстрый старт, callbacks, DMA/IT единообразно. Минус: порядок
тактов, deep power down, regulator и calibration виден только в
исходнике HAL и RM0440.

## LL

LL оставляет порядок тебе, но даёт имена операций:
`LL_ADC_StartCalibration()`, `LL_ADC_Enable()`,
`LL_ADC_REG_SetSequencerRanks()`,
`LL_ADC_SetChannelSamplingTime()`, `LL_ADC_REG_StartConversion()`.
Это хороший средний слой для ответственного кода: читаемо и близко
к железу.

## Регистры

Полный проверяемый фрагмент лежит в
`examples/adc_pa0_registers.c`. Ключевой порядок:

1. Включить такты GPIOA и ADC12: `RCC->AHB2ENR`.
2. PA0 в analog mode: `GPIOA->MODER`, без подтяжки.
3. Задать источник/делитель ADC clock в `ADC12_COMMON->CCR`
   осознанно под тактовую схему проекта; пример использует
   synchronous HCLK/4 (`CKMODE=01`) и требует, чтобы частота ADC
   укладывалась в предел RM0440 для выбранного режима.
4. Выйти из deep power down: очистить `ADC_CR_DEEPPWD`.
5. Включить внутренний регулятор: `ADC_CR_ADVREGEN`, выдержать
   задержку стабилизации по RM0440.
6. Калибровка single-ended: `ADCALDIF=0`, затем `ADCAL=1`, ждать
   сброса `ADCAL` с таймаутом. Калибровать при выключенном ADC.
7. Sampling time канала 1 в `SMPR1.SMP1` по сопротивлению источника;
   в примере длинная выборка для медленного датчика.
8. Sequencer: один rank, `SQR1.L=0`, `SQ1=1` для ADC1_IN1.
9. Очистить `ADRDY`, включить `ADEN`, ждать `ADRDY` с таймаутом.
10. Очистить `EOC`, старт `ADSTART`, ждать `EOC`, читать `DR`.

Ошибки исходных упрощений: нельзя просто поставить `ADEN` после
reset; нельзя калибровать включённый ADC; нельзя ждать флаги без
таймаута; sampling time не выбирается «92 цикла всегда»; PA0 как
ADC1_IN1 проверяется по datasheet корпуса и схеме платы.

Синтаксис примера проверяется хостовым gcc с реальными
CMSIS-заголовками из локального проекта logger, без линковки
и без аппаратного теста.
