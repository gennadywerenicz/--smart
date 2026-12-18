# 06. Как устроен проект ESP-IDF

[← ESP-NOW](05-obrazec-esp-now.md) · [к модулю](README.md) ·
[дальше: проект STM32G474](07-ustroystvo-proekta-stm32g474.md)

Живой пример. В проекте десять осознанных настроек — PSRAM включена,
Flash 8 МиБ, своя таблица разделов. Они лежат в `sdkconfig.defaults`
на десять строк. А рядом `sdkconfig` на тысячи строк: полная
конфигурация, которую сгенерировала система. Коммитить надо десять
строк смысла, а не тысячи строк следствия. Кто коммитит следствие,
тот потом не может объяснить, чем его проект отличается от
стандартного.

Проект ESP-IDF — не одна папка с `main.c`, а набор компонентов,
конфигурации и таблицы разделов, который CMake собирает в образы
bootloader, partition table и приложения.

## Дерево

```text
project/
  CMakeLists.txt          верхний уровень: подключить IDF, имя проекта
  sdkconfig.defaults      воспроизводимые настройки проекта
  sdkconfig               сгенерированная полная конфигурация
  partitions.csv          своя таблица разделов, если нужна
  main/
    CMakeLists.txt        регистрация компонента main
    main.c                app_main(), сборка системы из компонентов
    Kconfig.projbuild     свои настройки проекта для menuconfig
  components/
    eye_adc/
      CMakeLists.txt      зависимости компонента
      include/eye_adc.h   публичный интерфейс
      eye_adc.c           реализация
    eye_spi/
    eye_espnow/
  managed_components/     скачанные зависимости Component Manager
  dependencies.lock       зафиксированные версии managed components
  build/                  сгенерированная сборка
  .gitignore
```

Не каждый файл обязателен. Минимальный проект — верхний
`CMakeLists.txt` и `main/` с кодом и своим `CMakeLists.txt`.

## Файлы по назначению

### Верхний `CMakeLists.txt`

```cmake
cmake_minimum_required(VERSION 3.16)
include($ENV{IDF_PATH}/tools/cmake/project.cmake)
project(esp32s3_search_demo)
```

Подключает сборочную систему ESP-IDF и задаёт имя проекта. Здесь же
при необходимости ограничивают список компонентов, задают
`EXTRA_COMPONENT_DIRS`, версию и другие параметры проекта. Порядок
строк важен: сначала `project.cmake`, затем `project(...)`.

### `main/CMakeLists.txt`

Регистрирует компонент `main`: исходники, include-папки,
зависимости. `main` особенный и автоматически требует все компоненты
сборки, поэтому REQUIRES в примерах часто отсутствует. Это удобство
для приложения, а не образец для своих библиотек.

### `main/main.c`

Точка входа `app_main()`. Хорошая роль `main` — собрать систему:
инициализировать компоненты в правильном порядке, создать задачи,
связать очереди. Драйверная кухня и протоколы живут в компонентах,
иначе `main.c` превращается в свалку, где ADC, радио и бизнес-логика
лежат одной кучей и меняются только вместе.

### `components/<имя>/`

Собственный компонент: публичный заголовок в `include/`, реализация
в `.c`, зависимости в `CMakeLists.txt`. Компонент ESP-IDF может
также содержать `Kconfig`, `idf_component.yml`, тесты и примеры.
Граница компонента — это граница ответственности и зависимостей.

### `sdkconfig.defaults` и `sdkconfig`

- `sdkconfig.defaults` — короткий список осознанных настроек проекта:
  target-зависимые опции, PSRAM, размер Flash, partition table,
  уровни логов. Его коммитят.
- `sdkconfig` — полная сгенерированная конфигурация после
  `set-target`/`menuconfig`. Она зависит от версии IDF и локальных
  выборов. Обычно её не коммитят, если проект воспроизводится из
  `sdkconfig.defaults`; если команда решила фиксировать точную
  конфигурацию, это отдельное явное решение.
- `sdkconfig.old` — резервная копия после изменения конфигурации,
  не исходник.

`idf.py menuconfig` редактирует конфигурацию через Kconfig.
Свои параметры проекта описывают в `main/Kconfig.projbuild` или
`Kconfig` компонента, а не магическими `#define` по всему коду.

### `partitions.csv`

Таблица разделов Flash: NVS, PHY init, factory/OTA app, storage.
Нужна, когда стандартной таблицы мало: OTA A/B, большой NVS,
LittleFS/FAT, coredump. В `sdkconfig.defaults` указывают
`CONFIG_PARTITION_TABLE_CUSTOM=y` и имя файла. Ошибка в таблице
может стереть данные или сделать OTA невозможной, поэтому размеры
и смещения проверяют до прошивки.

### `managed_components/` и `dependencies.lock`

Component Manager скачивает внешние компоненты по
`idf_component.yml` в `managed_components/`. Эту папку обычно не
коммитят: она воспроизводится. `dependencies.lock` фиксирует
разрешённые версии и хэши; его обычно коммитят, чтобы сборка не
поплыла от нового релиза зависимости.

### `build/`

Сгенерированные объектники, библиотеки, `sdkconfig.h`, ELF, MAP,
BIN, bootloader и partition table. Не редактировать руками и не
коммитить. Чистая проверка проекта — удалить `build/` и собрать
заново из исходников и `sdkconfig.defaults`.

## Как проходит сборка

1. `export.sh`/`export.ps1` настраивает `IDF_PATH`, тулчейн и Python.
2. `idf.py set-target esp32s3` выбирает чип и пересоздаёт конфигурацию.
3. CMake читает верхний проект, находит компоненты, раскрывает
   REQUIRES/PRIV_REQUIRES и Kconfig.
4. Генерируются `build/config/sdkconfig.h` и правила Ninja/Make.
5. Компилируются компоненты IDF и проекта, линкуются в ELF.
6. Из ELF делаются BIN приложения, bootloader и partition table;
   MAP показывает, что заняло Flash/RAM.
7. `idf.py flash` пишет образы по адресам таблицы разделов,
   `monitor` показывает лог и декодирует адреса падений по ELF.

## Что коммитить

Коммитить: исходники, заголовки, CMakeLists, Kconfig,
`sdkconfig.defaults`, `partitions.csv`, `idf_component.yml`,
`dependencies.lock`, README, тесты, `.gitignore`.

Не коммитить: `build/`, `sdkconfig`, `sdkconfig.old`,
`managed_components/`, ELF/BIN/MAP как обычные исходники, секреты,
пароли Wi-Fi, ключи подписи. Релизный BIN хранят как артефакт релиза
с версией и контрольной суммой, а не как замену исходникам.
