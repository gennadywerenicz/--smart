# 08. Сравнение устройства проектов ESP-IDF и STM32G474

[← проект STM32](07-ustroystvo-proekta-stm32g474.md) ·
[к модулю](README.md) ·
[дальше: поиск STM32](09-poisk-stm32g474.md)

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

Общий принцип одинаковый: конфигурация, драйверы, приложение и
артефакты сборки не смешивать. Разница в том, где живёт правда:
у ESP-IDF — компоненты+Kconfig+partitions, у STM32 — .ioc+linker+
startup+HAL/LL/CMSIS.
