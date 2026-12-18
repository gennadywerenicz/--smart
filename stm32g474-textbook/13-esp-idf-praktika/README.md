# 13. ESP-IDF на практике: найти, достать, собрать

Идея и исходники: Геннадий Веренич (Gennady Werenicz).

Живой пример. Надо померить батарейку на GPIO1. Путь без интернета:
карта модуля 12 говорит «ADC oneshot», в установленном ESP-IDF лежит
пример `examples/peripherals/adc/oneshot_read`, его README объясняет
пины, заголовок `esp_adc/adc_oneshot.h` — контракт функций. Берём из
примера цепочку из пяти вызовов, кладём в свой компонент, собираем.
Всё уже на диске, Google для этого не нужен — нужен порядок.

Отдельный практический модуль после карты возможностей: как по задаче
найти готовый пример в установленном ESP-IDF, понять описание функции
в заголовке, перенести только нужные куски в свой компонент и собрать.
Проверено по установленному ESP-IDF **5.3.2**. Карта «надо это — бери
это» остаётся в [модуле 12](../12-hranenie-i-karty/README.md), здесь
не карта, а рабочий алгоритм поиска и три образца: ADC, SPI Slave,
ESP-NOW, устройство проектов ESP-IDF и STM32G474,
поиск STM32 и переход HAL→LL→регистры.

## Маршрут

Шпаргалка маршрута:

| Раздел | Вопрос | Файл |
|---|---|---|
| 01 | Где искать без Google: examples, README, .h, Kconfig? | [01-poisk-bez-google.md](01-poisk-bez-google.md) |
| 02 | Что такое REQUIRES и PRIV_REQUIRES? | [02-requires.md](02-requires.md) |
| 03 | Образец: добавить ADC батарейки | [03-obrazec-adc.md](03-obrazec-adc.md) |
| 04 | Образец: SPI Slave Глаза, DMA и PSRAM | [04-obrazec-spi-slave.md](04-obrazec-spi-slave.md) |
| 05 | Образец: ESP-NOW Глаза | [05-obrazec-esp-now.md](05-obrazec-esp-now.md) |
| 06 | Как устроен проект ESP-IDF и какие файлы коммитить? | [06-ustroystvo-proekta-esp-idf.md](06-ustroystvo-proekta-esp-idf.md) |
| 07 | Как устроен проект STM32G474 CubeMX/CMake? | [07-ustroystvo-proekta-stm32g474.md](07-ustroystvo-proekta-stm32g474.md) |
| 08 | Чем проекты ESP-IDF и STM32 различаются? | [08-sravnenie-proektov-esp-stm.md](08-sravnenie-proektov-esp-stm.md) |
| 09 | Где искать STM32G474: CubeG4, HAL/LL, RM0440, CMSIS? | [09-poisk-stm32g474.md](09-poisk-stm32g474.md) |
| 10 | HAL→LL→регистры на ADC PA0 | [10-hal-ll-registry-adc.md](10-hal-ll-registry-adc.md) |
| Примеры | ESP32-S3 проект из трёх компонентов и ADC G474 на регистрах | [examples/README.md](examples/README.md) |

## Ключевые слова поиска

ESP-IDF 5.3.2, examples, README, header, Doxygen, Kconfig,
menuconfig, sdkconfig.defaults, CMakeLists.txt, idf_component_register,
REQUIRES, PRIV_REQUIRES, main component, ADC oneshot, esp_adc,
ADC_CHANNEL_0, GPIO1, calibration, SPI slave, esp_driver_spi,
SPI_DMA_CH_AUTO, MALLOC_CAP_DMA, MALLOC_CAP_SPIRAM, trans_len,
ESP-NOW, esp_now, esp_wifi, nvs_flash, esp_netif, esp_event,
peer, channel, ifidx, project structure, sdkconfig.defaults,
partitions.csv, managed_components, CubeMX, .ioc, Core, Drivers,
CMSIS, HAL, LL, startup, linker script, RM0440, errata, ADC1_IN1,
PA0, DEEPPWD, ADVREGEN, ADCAL, ADRDY, EOC.

## Вердикт аудита исходника

Ценно: алгоритм «карта → пример → заголовок → свой компонент →
сборка» и правило не тащить весь пример целиком.

Исправлено по реальному ESP-IDF 5.3.2: часть путей примеров в
исходнике не существует; заголовки драйверов лежат не в одном
`components/driver`, а в `esp_driver_spi`, `esp_driver_gpio`,
`esp_adc` и других компонентах; в примерах `main/CMakeLists.txt`
обычно нет REQUIRES, потому что компонент `main` особенный и
автоматически требует все компоненты сборки; ADC на ESP32-S3
GPIO1 — это ADC1 channel 0, но в официальном примере для не-ESP32
стоят channel 2/3; SPI DMA-буфер нельзя просто класть в PSRAM;
ESP-NOW требует NVS, netif, event loop, Wi-Fi и канал/интерфейс
peer, а не только `esp_now_init()`.

Аппаратного теста модуля не было. На железе не проверялось.
Пример собран для esp32s3.
