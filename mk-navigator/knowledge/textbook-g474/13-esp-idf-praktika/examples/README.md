# Примеры модуля 13

[← к модулю](../README.md)

Два примера — по одному на каждый мир модуля. ESP32-S3: три
компонента, собранные по алгоритму «карта → пример → заголовок → свой
компонент». STM32G474: тот же ADC, но на регистрах. Оба проверены
сборкой и синтаксисом, ни один — на железе.

## ESP32-S3: поиск и компоненты

`esp32s3-search-demo/` — собираемый проект ESP-IDF 5.3.2:

- `main/` только собирает систему;
- `components/eye_adc/` — ADC GPIO1, `PRIV_REQUIRES esp_adc`;
- `components/eye_spi/` — SPI Slave, внутренний DMA-буфер и копия в PSRAM;
- `components/eye_espnow/` — NVS/netif/event/Wi-Fi/ESP-NOW и peer;
- `sdkconfig.defaults` — PSRAM включать под конкретную плату;
- `.gitignore` — build/sdkconfig/managed_components не коммитить.

Сборка:

```sh
. "$IDF_PATH/export.sh"
cd esp32s3-search-demo
idf.py set-target esp32s3
idf.py build
```

Проверено сборкой для esp32s3 на ESP-IDF 5.3.2, образ приложения
`0xb6db0` байт — около 731 КиБ. Аппаратного теста не было, на железе
не проверялось; пины и MAC — конфигурация
образца, PSRAM на плате может отсутствовать.

## STM32G474: ADC на регистрах

`adc_pa0_registers.c` — PA0/ADC1_IN1: такты GPIO/ADC, analog mode,
ADC clock, deep power down, regulator, calibration, sampling time,
sequencer, ADRDY/EOC с таймаутами.

Проверка синтаксиса хостовым gcc с реальными заголовками
`stm32g474xx.h`, без линковки и аппаратного теста. На железе не
проверялось.
