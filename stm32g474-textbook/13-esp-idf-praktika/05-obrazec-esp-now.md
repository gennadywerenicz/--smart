# 05. Образец: ESP-NOW Глаза

[← SPI Slave](04-obrazec-spi-slave.md) · [к модулю](README.md) ·
[примеры](examples/README.md)

Задача: Глаз отправляет Мозгу короткий пакет события без роутера.

Живой пример. Пакет события — 16 байт: кто, что, напряжение батареи,
счётчик. Отправка — один вызов `esp_now_send()`. А вот до него —
двенадцать шагов инициализации: NVS, netif, event loop, Wi-Fi, канал,
peer. Кто пишет только `esp_now_init()` и удивляется, что не
отправляется, тот пропустил одиннадцать шагов из двенадцати.

## Шаг 0. Карта

Модуль 12: чип-чип без роутера → ESP-NOW → заголовок `esp_now.h`,
компонент `esp_wifi`. Но одного `esp_now_init()` мало.

## Шаг 1. Пример

```text
$IDF_PATH/examples/wifi/espnow/
  README.md
  main/espnow_example_main.c
  main/espnow_example.h
  main/Kconfig.projbuild
```

Читать README и Kconfig: канал, режим STA/AP, PMK, power save и
длина пакета в примере задаются конфигурацией.

## Шаг 2. Полная цепочка инициализации

По официальному примеру 5.3.2 порядок такой:

1. `nvs_flash_init()`; при `ESP_ERR_NVS_NO_FREE_PAGES` или
   `ESP_ERR_NVS_NEW_VERSION_FOUND` пример стирает NVS и повторяет.
   В рабочем устройстве стирание NVS — решение проекта: там могут
   лежать привязка и настройки, молча стирать нельзя.
2. `esp_netif_init()`.
3. `esp_event_loop_create_default()`.
4. `esp_wifi_init(&cfg)`.
5. `esp_wifi_set_storage(WIFI_STORAGE_RAM)`, если настройки Wi-Fi
   не должны писаться во Flash.
6. `esp_wifi_set_mode(WIFI_MODE_STA)` для Глаза-станции.
7. `esp_wifi_start()`.
8. `esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE)`.
9. `esp_now_init()`.
10. Callbacks send/recv, если нужны подтверждения и приём.
11. `esp_now_add_peer()` с заполненными `peer_addr`, `channel`,
    `ifidx = ESP_IF_WIFI_STA`, `encrypt`.
12. `esp_now_send(peer_mac, packet, len)`.

Peer нельзя описывать только MAC и каналом: `ifidx` должен совпадать
с интерфейсом Wi-Fi, канал peer — с каналом радио, иначе отправка
будет падать или уходить не туда. Broadcast MAC
`FF:FF:FF:FF:FF:FF` тоже добавляется как peer, если нужен broadcast.

Callback ESP-NOW вызывается из Wi-Fi task: там нельзя делать долгую
работу, писать файлы и ждать. Callback только кладёт событие в
очередь, обработка — в своей задаче. Успех `esp_now_send()` означает
постановку в отправку, результат доставки смотреть в send callback,
а прикладное подтверждение Мозга — отдельным пакетом протокола.

## Свой компонент

`examples/esp32s3-search-demo/components/eye_espnow/`:

- публичный API: `eye_espnow_init(channel, peer_mac)` и
  `eye_espnow_send_motion()`;
- реализация прячет NVS/netif/event/Wi-Fi/ESP-NOW;
- CMake: `REQUIRES esp_common`,
  `PRIV_REQUIRES esp_wifi nvs_flash esp_netif esp_event`.

MAC Мозга в примере — placeholder из конфига вызова, в рабочем Глазе
он берётся из привязки/NVS, а не зашивается выдуманным адресом.
Канал обоих устройств должен совпадать; если Мозг сидит на роутере,
канал задаёт роутер и может меняться — и Глаз на старом канале будет
кричать в пустоту, формально без единой ошибки. На железе не
проверялось.
