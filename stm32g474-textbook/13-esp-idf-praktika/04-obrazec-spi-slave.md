# 04. Образец: SPI Slave Глаза

[← ADC](03-obrazec-adc.md) · [к модулю](README.md) ·
[дальше: ESP-NOW](05-obrazec-esp-now.md)

Задача: внешняя фотоловушка — SPI master, ESP32-S3 Глаза слушает
кусками. Пример пинов: CS GPIO10, MOSI GPIO11, SCLK GPIO12,
MISO GPIO13. Это конфигурация образца, не универсальная распиновка:
проверить strapping, flash/PSRAM и занятость пинов конкретной платы.

## Шаг 0. Карта

Модуль 12: чип слушает по SPI → SPI Slave → заголовок
`driver/spi_slave.h`, компонент `esp_driver_spi`. SDMMC здесь не
помогает: он host, притвориться SD-картой через него нельзя.

## Шаг 1. Пример

```text
$IDF_PATH/examples/peripherals/spi_slave/
  receiver/main/app_main.c
  sender/main/app_main.c
```

Receiver — нужная сторона. Sender полезен как второй ESP для стенда.
В receiver есть handshake GPIO и callbacks post-setup/post-trans;
для фотоловушки handshake может отсутствовать, тогда протокол и
готовность задаёт сама ловушка, а не пример.

## Шаг 2. Что достать

1. `spi_bus_config_t`: MOSI/MISO/SCLK, quad-пины `-1`, если не нужны.
2. `spi_slave_interface_config_t`: mode, CS, queue_size, callbacks.
3. `spi_slave_initialize(SPI2_HOST, ..., SPI_DMA_CH_AUTO)`.
4. Транзакция: `length` — запрошенная длина **в битах**,
   `trans_len` после завершения — фактически переданная длина
   **в битах**. Возвращать вызывающему надо `trans_len / 8`, а не
   обещанный размер буфера.
5. Подтяжки MOSI/SCLK/CS, если мастер может отсутствовать, чтобы
   не ловить мусорные фронты.

Mode 0 нельзя назначать «потому что у SD всегда 0» без проверки
конкретной ловушки: режим, порядок бит, максимальная частота и
семантика команд SD-протокола проверяются по её поведению/анализатору.
SPI Slave сам по себе ещё не эмуляция SD-карты.

## DMA и PSRAM: главная поправка

В исходнике буфер приёма выделялся сразу в PSRAM:

```c
heap_caps_malloc(4096, MALLOC_CAP_SPIRAM)
```

Для DMA-транзакции это неверный путь. Заголовок `spi_slave.h`
требует DMA-capable память; буфер должен начинаться на границе слова
и иметь длину, кратную 4 байтам. Правильная схема Глаза:

```text
SPI DMA -> небольшой внутренний DMA-буфер -> memcpy -> кольцо PSRAM
```

В собираемом примере `eye_spi` выделяет внутренний буфер через
`heap_caps_aligned_alloc(..., MALLOC_CAP_DMA | MALLOC_CAP_INTERNAL)`,
принимает кусок, затем копирует фактически принятые байты в PSRAM,
если она есть. Если PSRAM нет или выделение не удалось, ошибка
возвращается явно, а не маскируется.

Флаг `SPI_SLAVE_TRANS_DMA_BUFFER_ALIGN_AUTO` может заставить драйвер
сам перевыделить неподходящий буфер, но это лишняя копия и потеря
предсказуемости; для Глаза лучше сразу давать правильный DMA-буфер.

## Свой компонент

`examples/esp32s3-search-demo/components/eye_spi/`:

- публичный API: init по пинам и `eye_spi_receive_to_psram()`;
- реализация прячет `driver/spi_slave.h`, `driver/gpio.h`,
  `esp_heap_caps.h`;
- CMake: `REQUIRES esp_common`,
  `PRIV_REQUIRES esp_driver_spi esp_driver_gpio heap`.

Аппаратно проверять анализатором: CS, mode, длина транзакции,
`trans_len`, поведение при коротком пакете и при отсутствии мастера.
