# 12. Хранение и карты возможностей

Идея и исходники: Геннадий Веренич (Gennady Werenicz).

Отдельный модуль после памяти: что где хранить и как быстро выбрать
средство под задачу на ESP32-S3 или STM32G474, не уча всю документацию
наизусть. Память как таковая — модуль
[11-pamyat](../11-pamyat/README.md), здесь только энергонезависимое
хранение, карты возможностей и SD-интерфейсы.

## Маршрут

| Раздел | Вопрос | Файл |
|---|---|---|
| 01 | NVS: библиотека, раздел или формат? Что хранить где? | [01-hranenie-nvs.md](01-hranenie-nvs.md) |
| 02 | Что умеет ESP32-S3 и что брать под задачу? | [02-karta-esp32s3.md](02-karta-esp32s3.md) |
| 03 | Что умеет STM32G474 и чем он не ESP32? | [03-karta-stm32g474.md](03-karta-stm32g474.md) |
| 04 | SDMMC или SPI Slave для Глаза фотоловушки? | [04-sdmmc-spi-glaz.md](04-sdmmc-spi-glaz.md) |
| Примеры | Таблица разделов, выбор хранилища, тесты | [examples/README.md](examples/README.md) |

## Ключевые слова поиска

NVS, nvs_flash, partition table, partitions.csv, namespace, key-value,
wear levelling, commit, eFuse, SPIFFS, LittleFS, FatFs, OTA, ESP-NOW,
Wi-Fi, BLE, NimBLE, TWAI, MCPWM, LEDC, RMT, PCNT, ADC, DAC, Ethernet,
Zigbee, Thread, Matter, A2DP, STM32G474, HAL, LL, CMSIS, FDCAN, HRTIM,
OPAMP, COMP, QUADSPI, FSMC, AES, RNG, USB, SDMMC, SDSPI, SPI slave,
SD card, фотоловушка, Глаз.

## Вердикт аудита исходника

Ценно: «три лица NVS» и сама идея карты «надо это — бери это». Карта
не заменяет документацию, а даёт точку входа за секунды.

Исправлено: заголовки ESP-IDF 5.x, отсутствие у S3 Ethernet MAC, DAC,
Bluetooth Classic/A2DP и IEEE 802.15.4, статус SPIFFS и LittleFS,
необратимость eFuse, количества интерфейсов G474, отсутствие AES и
FMC у G474, пины SDMMC через GPIO matrix, а не фиксированные, и
главное — SDMMC это только host, притвориться SD-картой для ловушки
через него нельзя.

Аппаратного теста модуля не было.
