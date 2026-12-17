# Отличия настройки STM32 и ESP32-S3

## Философия

| Тема | STM32 (G474) | ESP32-S3 |
|---|---|---|
| Кто главный | Ваш код: reset -> SystemInit -> main, ОС по выбору | Bootloader + ESP-IDF + FreeRTOS всегда; app_main уже задача |
| Конфигурация | CubeMX/HAL или регистры, дерево тактов вручную | menuconfig/sdkconfig.defaults + код; CubeMX нет |
| Тактирование | HSI/HSE/PLL, voltage scaling и flash latency до подъёма частоты, kernel clock периферии в CCIPR | XTAL 40 МГц, CPU до 240 МГц настраивается конфигом; периферийные такты в основном драйверы; PM/DFS может снижать частоту |
| Пины | AF по datasheet конкретного пина и корпуса | GPIO matrix: почти любая функция на многие пины, но strapping/USB/UART0/flash-PSRAM ограничения жёсткие |
| Уровни | Часть пинов FT 5 В по datasheet | Только 3,3 В, 5 В на вход нельзя |
| Прерывания | NVIC, приоритет числом меньше = выше, флаг чистит код | Контроллер прерываний + FreeRTOS: ISR короткий, работа в задаче, FromISR API, IRAM при работе с flash |
| PWM | TIM с PSC/ARR/CCR, dead time, break | LEDC (свет, вентилятор, серво допустимо) и MCPWM (моторы, сервы, синхронные события) |
| ADC | 12 бит, калибровка, DMA, точный для встроенного | 12 бит, шумнее и нелинейнее, калибровка curve fitting, ADC2 ограничен при радио |
| Шины | I2C/SPI/UART на фиксированных AF-пинах | Те же шины через matrix на выбор пинов, драйверы с очередями и DMA |
| Память | Flash и SRAM внутри, CCM у G474 без DMA | Внешняя flash, часто PSRAM; кэш и его отключение при записи flash — часть архитектуры |
| Прошивка | SWD/ST-Link, свой bootloader для OTA | USB Serial/JTAG или UART, разделы OTA A/B и rollback из коробки при настройке |
| Отладка | SWD, регистры, брейкпоинты | USB-JTAG/OpenOCD, лог ESP_LOG, coredump; printf в контуре дорог |
| Сон/питание | Stop/standby, токи по режимам | Light/deep sleep, wakeup источники, радио пики тока определяют питание |

## HAL -> ESP-IDF, построчно для портирования

| STM32 HAL/LL | ESP-IDF 5.x | Нюанс |
|---|---|---|
| `HAL_GPIO_WritePin` / BSRR | `gpio_set_level` | Сначала уровень, потом направление, чтобы не дёрнуть выход |
| `HAL_GPIO_ReadPin` | `gpio_get_level` | Подтяжки и strapping проверить до схемы |
| EXTI + `HAL_NVIC_SetPriority` | `gpio_install_isr_service` + `gpio_isr_handler_add` | В ISR флаг/очередь, не логика |
| `HAL_Delay` | `vTaskDelay` / `vTaskDelayUntil` | В контуре период через Until, не накопление дрейфа |
| SysTick / `HAL_GetTick` | `esp_timer_get_time`, `xTaskGetTickCount` | Метки времени монотонные, переполнение учитывать |
| TIM PWM `HAL_TIM_PWM_Start`, CCR | LEDC `ledc_timer_config`+`ledc_channel_config` или MCPWM `mcpwm_new_timer/operator/comparator/generator` | Серво: импульс в мкс, лимиты по паспорту серво |
| Input capture TIM | MCPWM capture или RMT/PCNT по задаче | Ультразвук: измерение эха с таймаутом, не pulseIn-ожидание без срока |
| `HAL_ADC_Start/GetValue`, DMA | `esp_adc/adc_oneshot.h`, `adc_continuous.h`, калибровка `adc_cali_*` | Старые `adc1_*` в 5.x удалены; сырой код не вольты |
| `HAL_I2C_Master_Transmit` | `driver/i2c_master.h`: `i2c_new_master_bus`, `i2c_master_bus_add_device`, `i2c_master_transmit` | Старый `driver/i2c.h` deprecated; таймаут обязателен |
| `HAL_SPI_Transmit` | `driver/spi_master.h`, транзакции с DMA | CS и скорость по ведомому, не по максимуму чипа |
| `HAL_UART_Transmit/Receive_IT` | `driver/uart.h`, ring buffer драйвера | Протокол с CRC и таймаутом, не atof по мусору |
| FDCAN | TWAI `driver/twai.h` | Классический CAN 2.0, не CAN FD; трансивер и терминаторы как обычно |
| Flash страницы, dual bank | NVS, разделы, OTA A/B | Dual bank сам откат не делает ни там, ни тут |
| IWDG | TWDT задач + RTC watchdog, внешний сторож по риску | Подписка задач и кормление по прогрессу |
| FreeRTOS вручную | FreeRTOS встроен, стек в байтах | Приоритеты с учётом системных задач радио |
| USB device HAL | Native USB Serial/JTAG GPIO19/20, USB OTG отдельно | Пины USB не отдавать под периферию |

## Портирование по шагам

1. Не тащить HAL-код: выделить чистую логику (конечный автомат, фильтры)
   и перенести её с хост-тестами, железо переписать драйверами IDF.
2. Карта пинов заново от схемы платы S3, а не от номеров STM32.
3. Один модуль за раз на столе: выход, датчик, связь, логика.
4. Сроки и токи перемерить: радио, flash-записи и PSRAM меняют картину.
5. Arduino-примеры как источник API не использовать: версии и пины там
   часто от другого чипа.
