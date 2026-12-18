# 08. Сравнение устройства проектов ESP-IDF и STM32G474

[← проект STM32](07-ustroystvo-proekta-stm32g474.md) ·
[к модулю](README.md) ·
[дальше: поиск STM32](09-poisk-stm32g474.md)

Живой пример. Один и тот же вопрос «где задаётся карта Flash» имеет
два разных адреса: у ESP-IDF — `partitions.csv`, у STM32 — linker
script. Кто ищет partitions.csv в проекте STM32, тот не найдёт ничего
и сделает неверный вывод. Сравнение ниже — шпаргалка, куда смотреть
в каждом мире.

| Вопрос | ESP-IDF | STM32G474 |
|---|---|---|
| Единица кода | Компонент с CMake и зависимостями | Модуль/папка; зависимости задаёт Makefile/CMake/IDE |
| Точка входа | `app_main()` | `main()` после startup и SystemInit |
| Конфигурация | Kconfig, `sdkconfig.defaults`, menuconfig | `.ioc` CubeMX, `hal_conf.h`, defines |
| Генератор | Примеры и компоненты; пины в коде/Kconfig | CubeMX генерирует init, MSP, прерывания |
| Драйверы | Компоненты IDF, REQUIRES/PRIV_REQUIRES | CMSIS + HAL/LL в Drivers |
| Карта Flash | Partition table CSV | Linker script и адреса секций |
| RAM/стек/куча | Компоненты, heap caps, стеки задач FreeRTOS | Linker script, startup, секции .data/.bss |
| Сборка | `idf.py build`, CMake+Ninja/Make | CubeIDE, Makefile или CMake + arm-none-eabi-gcc |
| Прошивка | esptool по UART/USB, адреса из partition table | ST-LINK/SWD, CubeProgrammer/OpenOCD |
| Отладка | Лог, coredump, GDB/OpenOCD по JTAG/USB | SWD, регистры, HardFault, MAP/ELF |
| OTA | Встроенные OTA разделы и rollback | Bootloader и карта Flash проектируются отдельно |
| Главный риск новичка | Пропустить компонент/Kconfig/partition | Стереть USER CODE, неверный linker/startup/AF |

Точки входа рядом — разница миров в десяти строках:

```c
/* ESP-IDF: main/main.c. FreeRTOS уже запущена до app_main,
   задачи и очереди можно создавать сразу. */
void app_main(void)
{
    /* init компонентов, xTaskCreate...; возврат из app_main — норма */
}
```

```c
/* STM32: Core/Src/main.c. До main() отработали startup и SystemInit(),
   дальше всё руками или генератором. */
int main(void)
{
    HAL_Init();
    SystemClock_Config();   /* такты: у ESP это sdkconfig, здесь — код */
    MX_GPIO_Init();         /* сгенерировано CubeMX, правки — в USER CODE */
    for (;;) {
        /* главный цикл — или osKernelStart(), если проект с RTOS */
    }
}
```

И карта Flash — та же правда, два формата. ESP-IDF, `partitions.csv`
(полный пример —
[partitions-example.csv](../12-hranenie-i-karty/examples/partitions-example.csv)):

```
# Name,   Type, SubType, Offset,  Size
nvs,      data, nvs,     0x9000,  0x6000
factory,  app,  factory, 0x10000, 1M
ota_0,    app,  ota_0,   ,        1M
```

STM32, linker script `STM32G474RETx_FLASH.ld` — та же карта, но линкеру:

```
/* MEMORY — где что лежит; секции .text/.data/.bss раскладываются ниже */
MEMORY
{
  FLASH (rx)  : ORIGIN = 0x08000000, LENGTH = 512K
  RAM   (xrw) : ORIGIN = 0x20000000, LENGTH = 96K
  CCMRAM (xrw): ORIGIN = 0x10000000, LENGTH = 32K
}
```

Кто ищет `partitions.csv` в проекте STM32, тому смотреть сюда; кто ищет
linker script у ESP — в `partitions.csv` и `sdkconfig`.

Общий принцип одинаковый: конфигурация, драйверы, приложение и
артефакты сборки не смешивать. Разница в том, где живёт правда:
у ESP-IDF — компоненты+Kconfig+partitions, у STM32 — .ioc+linker+
startup+HAL/LL/CMSIS. Выучить надо не две системы наизусть, а для
каждой — где её правда лежит.
