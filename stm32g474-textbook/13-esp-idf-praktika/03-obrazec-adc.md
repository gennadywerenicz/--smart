# 03. Образец: добавить ADC батарейки

[← REQUIRES](02-requires.md) · [к модулю](README.md) ·
[дальше: SPI Slave](04-obrazec-spi-slave.md)

Задача: ESP32-S3 меряет напряжение через делитель на GPIO1.

## Шаг 0. Карта

Модуль 12: померить напряжение → ADC oneshot → заголовок
`esp_adc/adc_oneshot.h`, компонент `esp_adc`. Старый
`driver/adc.h` для нового кода не брать.

## Шаг 1. Пример

```text
$IDF_PATH/examples/peripherals/adc/oneshot_read/
  README.md
  main/oneshot_read_main.c
  main/CMakeLists.txt
```

В примере для ESP32 стоят ADC1 channel 4/5, для остальных целей,
включая ESP32-S3, channel 2/3. Это пины примера, а не закон.
Для ESP32-S3 GPIO1 — ADC1 channel 0
(`components/soc/esp32s3/include/soc/adc_channel.h`:
`ADC1_GPIO1_CHANNEL 0`). Надёжнее не держать соответствие в голове,
а преобразовать GPIO в unit/channel функцией
`adc_oneshot_io_to_channel()` из заголовка.

## Шаг 2. Что достать из примера

Только цепочку:

1. `adc_oneshot_new_unit()` — создать ADC unit.
2. `adc_oneshot_config_channel()` — bitwidth и attenuation.
3. `adc_oneshot_read()` — сырой отсчёт.
4. Калибровка `adc_cali_*`, если нужны милливольты, а не сырой код.
5. `adc_oneshot_del_unit()` при завершении, если модуль выключается.

Не тащить в проект цикл примера, второй ADC и печать всех каналов.

Attenuation выбирается по диапазону на ножке после делителя, а не
«всегда DB_12». Сырой код 0..4095 при 12 битах не равен напряжению
батареи: нужны делитель, калибровка и проверка насыщения у краёв.

## Шаг 3. Свой компонент

В собираемом примере модуль лежит в
`examples/esp32s3-search-demo/components/eye_adc/`:

- публичный заголовок обещает `eye_adc_init(gpio)` и
  `eye_adc_read_raw()`, типов ESP-IDF ADC наружу не показывает;
- реализация включает `esp_adc/adc_oneshot.h`;
- CMake: `REQUIRES esp_common`, `PRIV_REQUIRES esp_adc`.

Так потребитель зависит от интерфейса батарейки, а не от внутренностей
ADC-драйвера.

## Проверка

Сборка проекта из `examples/` проверяет заголовки, компоненты и
линковку для esp32s3. Аппаратно отдельно проверить: делитель не
превышает допустимое напряжение GPIO, земля общая, отсчёт не упирается
в 0/4095, калиброванные милливольты сходятся с мультиметром.
