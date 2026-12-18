# 02. Карта возможностей ESP32-S3

[Назад: хранение и NVS](01-hranenie-nvs.md) · [К индексу](README.md) ·
[Дальше: карта STM32G474](03-karta-stm32g474.md)

Живой пример. Задача: померить напряжение, отправить пакет соседу без
роутера и покрутить вентилятор ШИМом. По карте ниже это три строки:
ADC oneshot, ESP-NOW, LEDC — и три заголовка, с которых начинать.
А задача «подключить Bluetooth-колонку» по той же карте умирает за
пять секунд: A2DP у S3 нет, и это лучше узнать из карты, чем после
недели попыток. Карта не учит пользоваться средством, она отвечает
на вопрос «средство вообще есть и где его искать».

Заголовки — ESP-IDF 5.x (проверено по 5.3.2). Старые `driver/i2c.h`,
`driver/mcpwm.h`, `driver/rmt.h`, `driver/adc.h`, `touch_pad_*` в 5.x
устарели или удалены. Дальше — шпаргалки по темам: надо → бери.

## Память и хранение

| Надо | Бери |
|---|---|
| Переменные | SRAM; большой буфер — PSRAM, если модуль с ней (модуль 11) |
| Настройки по имени | NVS, раздел 01 |
| Файлы | LittleFS (внешний компонент) или SPIFFS (legacy); SD + FatFs |
| OTA | `esp_ota_ops.h`, `esp_https_ota.h`, разделы A/B |
| Необратимое | eFuse `esp_efuse.h`, только осознанно |

## Задачи и синхронизация

| Надо | Бери |
|---|---|
| Параллельные работы | FreeRTOS task, стек в байтах, ядро и приоритет по срокам |
| Данные между задачами | Queue структур, не строк |
| Только сигнал | Semaphore, EventGroup, task notification |
| Общая переменная | Mutex; из ISR — только FromISR API |
| Поток байт | Ring buffer `freertos/ringbuf.h` |
| События драйверов | Event loop `esp_event.h` |

Старт пары «задача + очередь» — скелет, от которого пляшут:

```c
/* Куда: main компонента. Стек задачи в байтах, очередь — структур,
   не строк: копируется целиком, парсить нечего. */
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"

typedef struct { int32_t temp_x10; uint32_t seq; } sample_t;
static QueueHandle_t s_samples;

static void measure_task(void *arg)
{
    sample_t s = { .temp_x10 = 553, .seq = 1 }; /* замер подставит ADC */
    for (;;) {
        xQueueSend(s_samples, &s, pdMS_TO_TICKS(100));
        /* очередь полна — ждём 100 мс, а не теряем замер молча */
        s.seq++;
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}

void app_main(void)
{
    s_samples = xQueueCreate(8, sizeof(sample_t)); /* 8 замеров запаса */
    xTaskCreatePinnedToCore(measure_task, "measure", 4096,
                            NULL, 5, NULL, 1);     /* стек 4096 байт, ядро 1 */
}
```

## Провода

| Надо | Бери | Оговорка |
|---|---|---|
| Быстро к периферии, S3 главный | SPI master `driver/spi_master.h` | 2 пользовательских SPI: SPI2/SPI3 |
| S3 слушает как устройство | SPI slave `driver/spi_slave.h` | Так Глаз притворяется SD для ловушки, раздел 04 |
| Датчики по 2 проводам | I2C `driver/i2c_master.h`, `driver/i2c_slave.h` | Новый API, не `driver/i2c.h` |
| Терминал, модуль, другой чип | UART `driver/uart.h` | UART0 — консоль, не отдавать без нужды |
| CAN в машине/промке | TWAI `driver/twai.h` | Нужен внешний трансивер, терминаторы на концах |
| Звук | I2S `driver/i2s_std.h` и родственные | 2 контроллера I2S |
| USB | USB OTG + TinyUSB, USB Serial/JTAG | GPIO19/20 — native USB, не занимать |
| SD-карта своя | SDMMC host или SDSPI, раздел 04 | Host, не slave |
| Ethernet | **Встроенного MAC нет** | Только внешний SPI-Ethernet чип (W5500 и т.п.) через `esp_eth` с драйвером чипа. `esp_eth.h` сам по себе провода не даёт |

## Радио

| Надо | Бери | Оговорка |
|---|---|---|
| Чип-чип без роутера | ESP-NOW `esp_now.h` | Канал совпадает с Wi-Fi каналом; шифрование и привязка — проектом |
| К роутеру/в интернет | Wi-Fi STA `esp_wifi.h` | Пароль не в коде |
| Своя точка доступа | Wi-Fi AP | |
| Телефон рядом, датчик, пульт | BLE, NimBLE | **Bluetooth Classic и A2DP у S3 нет**: колонку по A2DP не подключить, это классический ESP32 |
| Zigbee/Thread/Matter по радио | **IEEE 802.15.4 у S3 нет** | Нужен внешний радиомодуль или чип семейства H2/C6. Matter поверх Wi-Fi возможен как программный стек, но не Thread-радио |
| LoRa, GPS | Внешний модуль по SPI/UART | В чипе нет |

Отправка соседу без роутера — одна строка, вся работа до неё
(Wi-Fi init, `esp_now_init()`, добавление peer; полный вариант —
[eye_espnow](../13-esp-idf-praktika/examples/esp32s3-search-demo/components/eye_espnow/eye_espnow.c)):

```c
/* Куда: компонент радио, после инициализации Wi-Fi и ESP-NOW. */
#include "esp_now.h"

typedef struct __attribute__((packed)) {
    uint32_t seq;
    int16_t  temp_x10;
} packet_t;

static const uint8_t peer_mac[6] = {0x02, 0x00, 0x00, 0x00, 0x00, 0x01};
                                    /* MAC соседа, свой у каждой пары */

esp_err_t send_sample(uint32_t seq, int16_t temp_x10)
{
    packet_t p = { .seq = seq, .temp_x10 = temp_x10 };
    return esp_now_send(peer_mac, (const uint8_t *)&p, sizeof(p));
    /* ESP_OK = пакет ушёл в драйвер, а не «сосед получил»:
       доставку подтверждает callback или ответный пакет */
}
```

## Аналог и сила

| Надо | Бери | Оговорка |
|---|---|---|
| Напряжение, датчик | ADC `esp_adc/adc_oneshot.h` + калибровка `adc_cali` | ADC1 GPIO1–10 надёжнее; ADC2 конфликтует с радио в ряде режимов |
| Аналоговый выход | **DAC у S3 нет** | PWM+фильтр, SDM `driver/sdm.h` или внешний DAC по I2C/SPI |
| ШИМ LED/серво/вентилятор | LEDC `driver/ledc.h` | |
| Мотор точно, пары ключей | MCPWM `driver/mcpwm_*.h` | Новый API по частям: timer/oper/cmpr/gen |
| Импульсы, энкодер | PCNT `driver/pcnt.h` | |
| Точный протокол по времени, WS2812, ИК | RMT `driver/rmt_tx.h`, `driver/rmt_rx.h` | Не «любой 1-Wire из коробки»: протокол описываешь сам |
| Касание | Touch `driver/touch_sens.h` | |
| Температура кристалла | `driver/temperature_sensor.h` | Не термометр воздуха |

Вентилятор ШИМом из живого примера — LEDC целиком:

```c
/* Куда: инициализация вентилятора. Таймер задаёт частоту и разрядность,
   канал привязывает таймер к пину. */
#include "driver/ledc.h"
#include "esp_err.h"

void fan_init(void)
{
    ledc_timer_config_t timer = {
        .speed_mode      = LEDC_LOW_SPEED_MODE,
        .timer_num       = LEDC_TIMER_0,
        .duty_resolution = LEDC_TIMER_10_BIT,   /* duty 0..1023 */
        .freq_hz         = 25000,               /* 25 кГц — стандарт вентиляторов */
        .clk_cfg         = LEDC_AUTO_CLK,
    };
    ESP_ERROR_CHECK(ledc_timer_config(&timer));

    ledc_channel_config_t ch = {
        .speed_mode = LEDC_LOW_SPEED_MODE,
        .channel    = LEDC_CHANNEL_0,
        .timer_sel  = LEDC_TIMER_0,
        .gpio_num   = 12,                       /* пин своей платы */
        .duty       = 0,
        .hpoint     = 0,
    };
    ESP_ERROR_CHECK(ledc_channel_config(&ch));

    ESP_ERROR_CHECK(ledc_set_duty(LEDC_LOW_SPEED_MODE,
                                  LEDC_CHANNEL_0, 512)); /* 512/1024 = 50% */
    ESP_ERROR_CHECK(ledc_update_duty(LEDC_LOW_SPEED_MODE, LEDC_CHANNEL_0));
    /* set без update duty не применит: пара вызовов всегда вместе */
}
```

## Сон, безопасность, сеть

- Deep/light sleep `esp_sleep.h`, пробуждение EXT0/EXT1/таймер/touch;
  в deep sleep RAM не сохраняется, кроме RTC-памяти.
- Watchdog: task WDT подписывает рабочие задачи, кормится по прогрессу.
- Крипто: mbedTLS, аппаратные AES/SHA/RSA-ускорители S3, RNG
  `esp_random.h`. Secure Boot и Flash Encryption — необратимые
  eFuse-решения, включать только по процедуре.
- HTTP server/client, MQTT, WebSocket — компоненты ESP-IDF; токены и
  пароли не в коде и не в Git.

Правило карты: знаешь, что средство есть и где его документация.
Детали, пины и ограничения проверяешь по своей плате и версии IDF.
Строки «нет» в шпаргалках — самые ценные: DAC, Ethernet MAC,
Bluetooth Classic и IEEE 802.15.4 у S3 отсутствуют, и никакая
библиотека их не добавит — только внешний чип или другой контроллер.
