# 01. Поиск конкретики ESP-IDF без Google

[← к модулю](README.md) · [дальше: REQUIRES](02-requires.md)

Живой пример. Нужен SPI Slave. Вместо поиска по форумам, где половина
ответов под ESP-IDF 4.x, открываем установленный IDF: пример
`examples/peripherals/spi_slave/receiver` показывает порядок вызовов,
его README — пины и ограничения, а заголовок `driver/spi_slave.h` —
точный контракт именно вашей версии 5.3.2. Три места, три роли, ноль
случайных блогов.

После установки ESP-IDF конкретика уже на диске. Для версии 5.3.2
корень обычно `$IDF_PATH`, например `~/esp/esp-idf`. Искать надо в
трёх местах, и у каждого своя роль:

1. **`examples/` — как вызывать.** Рабочий порядок инициализации,
   реальные структуры конфигурации, `Kconfig.projbuild`,
   `sdkconfig.defaults`, `main/CMakeLists.txt`.
2. **`README.md` примера — зачем и как подключать.** Цель примера,
   пины по умолчанию, ограничения, команды сборки. Читать первым.
3. **`.h` компонента — что делает функция.** Doxygen-комментарий над
   функцией: параметры, возвращаемое значение, ошибки, требования к
   порядку вызова и владению буферами. Пример показывает вызов,
   заголовок задаёт контракт.

Документация в `docs/` и онлайн нужна для архитектуры и ограничений,
но точная сигнатура именно установленной версии надёжнее всего видна
в её заголовке.

## Проверенные пути ESP-IDF 5.3.2

Шпаргалка путей — проверено по установленной версии, не по памяти:

| Надо | Пример в `$IDF_PATH` | Главный файл |
|---|---|---|
| NVS | `examples/storage/nvs_rw_value` | `main/nvs_value_example_main.c` |
| FreeRTOS статистика | `examples/system/freertos/real_time_stats` | `main/real_time_stats_example_main.c` |
| SPI Master | `examples/peripherals/spi_master/lcd` | `main/spi_master_example_main.c` |
| SPI Slave | `examples/peripherals/spi_slave/receiver` | `main/app_main.c` |
| I2C | `examples/peripherals/i2c/i2c_eeprom` | `main/i2c_eeprom_main.c` |
| UART | `examples/peripherals/uart/uart_echo` | `main/uart_echo_example_main.c` |
| ESP-NOW | `examples/wifi/espnow` | `main/espnow_example_main.c` |
| Wi-Fi STA | `examples/wifi/getting_started/station` | `main/station_example_main.c` |
| Wi-Fi AP | `examples/wifi/getting_started/softAP` | `main/softap_example_main.c` |
| BLE NimBLE | `examples/bluetooth/nimble/bleprph` | `main/main.c`, `main/gatt_svr.c` |
| ADC oneshot | `examples/peripherals/adc/oneshot_read` | `main/oneshot_read_main.c` |
| LEDC PWM | `examples/peripherals/ledc/ledc_basic` | `main/ledc_basic_example_main.c` |
| PCNT | `examples/peripherals/pcnt/rotary_encoder` | `main/rotary_encoder_example_main.c` |
| Deep Sleep | `examples/system/deep_sleep` | `main/deep_sleep_example_main.c` |
| Task watchdog | `examples/system/task_watchdog` | `main/task_watchdog_example_main.c` |
| HTTP Server | `examples/protocols/http_server/simple` | `main/main.c` |
| HTTP Client | `examples/protocols/esp_http_client` | `main/esp_http_client_example.c` |
| MQTT | `examples/protocols/mqtt/tcp` | `main/app_main.c` |
| OTA | `examples/system/ota/simple_ota_example` | `main/simple_ota_example.c` |
| SD по SPI | `examples/storage/sd_card/sdspi` | `main/sd_card_example_main.c` |
| SD по SDMMC | `examples/storage/sd_card/sdmmc` | `main/sd_card_example_main.c` |
| GPIO | `examples/peripherals/gpio/generic_gpio` | `main/gpio_example_main.c` |

В исходном куске неверны, например, `system/freertos_example`,
`peripherals/i2c/i2c_simple`, `peripherals/spi_slave/main/...` и
`peripherals/pcnt/main/...`: в 5.3.2 структура вложеннее.

## Где лежат заголовки

Не все драйверы лежат в `components/driver`. В 5.3.2 драйверы
разъехались по компонентам `esp_driver_*`, `esp_adc` и другим.
Шпаргалка:

| Include | Компонент | Путь заголовка |
|---|---|---|
| `esp_adc/adc_oneshot.h` | `esp_adc` | `components/esp_adc/include/esp_adc/adc_oneshot.h` |
| `driver/spi_slave.h` | `esp_driver_spi` | `components/esp_driver_spi/include/driver/spi_slave.h` |
| `driver/gpio.h` | `esp_driver_gpio` | `components/esp_driver_gpio/include/driver/gpio.h` |
| `esp_now.h`, `esp_wifi.h` | `esp_wifi` | `components/esp_wifi/include/` |
| `nvs_flash.h`, `nvs.h` | `nvs_flash` | `components/nvs_flash/include/` |
| `esp_netif.h` | `esp_netif` | `components/esp_netif/include/esp_netif.h` |
| `esp_event.h` | `esp_event` | `components/esp_event/include/esp_event.h` |
| `esp_heap_caps.h` | `heap` | `components/heap/include/esp_heap_caps.h` |

Быстрый поиск по диску:

```sh
find "$IDF_PATH/components" -path '*/include/driver/spi_slave.h'
grep -R "spi_slave_transmit" -n "$IDF_PATH/components/esp_driver_spi/include"
grep -R "adc_oneshot_read" -n "$IDF_PATH/components/esp_adc/include"
```

## Алгоритм переноса примера

1. По карте модуля 12 определить средство: ADC, SPI Slave, ESP-NOW.
2. Открыть README примера: цель, пины, ограничения, Kconfig.
3. В главном `.c` найти не весь код, а цепочку: init → config →
   работа → deinit/ошибка.
4. Каждую незнакомую функцию проверить в `.h`: контракт, ошибки,
   кто владеет буфером, можно ли вызывать из ISR, нужен ли DMA.
5. Посмотреть `Kconfig.projbuild` и `sdkconfig.defaults`: часть
   поведения примера задаётся не кодом, а конфигурацией.
6. Перенести в свой компонент только нужное, пины и лимиты вынести
   в конфиг проекта, ошибки возвращать наверх.
7. Собрать. Первая ошибка компилятора/линкера — подсказка, какой
   заголовок, компонент или Kconfig пропущен, а не повод гуглить
   случайный блог под другую версию IDF. Компилятор в этом смысле
   честнее форума: он ругается на вашу версию, а не на чужую.

Команды проекта:

```sh
. "$IDF_PATH/export.sh"
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor
```

Порт зависит от платы и ОС. `set-target` нужен при создании проекта
или смене чипа, не перед каждой сборкой.
