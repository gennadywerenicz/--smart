# 07. Как устроен проект STM32G474

[← проект ESP-IDF](06-ustroystvo-proekta-esp-idf.md) ·
[к модулю](README.md) ·
[дальше: сравнение](08-sravnenie-proektov-esp-stm.md)

Живой пример. Написали свою функцию прямо в `main.c`, всё работает.
Через неделю поменяли пин в CubeMX, перегенерировали проект — функция
исчезла. Не потому, что CubeMX злой, а потому, что код лежал вне
`USER CODE BEGIN/END`, и генератор честно перезаписал свой файл.
У STM32-проекта свои правила дома, и их надо знать до первой
перегенерации, а не после.

Параллельный раздел, не продолжение ESP-IDF. У STM32 нет единого
`idf.py` и компонентов с REQUIRES: проект обычно генерирует CubeMX,
собирает CubeIDE/Makefile/CMake, а карта памяти задаётся linker script.

## Вариант CubeMX + CubeIDE

```text
project/
  project.ioc                 конфигурация CubeMX
  .project, .cproject         метаданные CubeIDE/Eclipse
  Core/
    Inc/                      заголовки приложения и конфигурации
      main.h
      stm32g4xx_hal_conf.h    какие HAL-модули включены
      stm32g4xx_it.h
    Src/
      main.c                  main(), SystemClock_Config(), MX_*_Init()
      stm32g4xx_hal_msp.c     пины, такты, DMA, NVIC для HAL
      stm32g4xx_it.c          обработчики прерываний
      system_stm32g4xx.c      SystemInit, VTOR, FPU, clock defaults
  Drivers/
    CMSIS/
      Core/Include/           core_cm4.h и ARM CMSIS
      Device/ST/STM32G4xx/
        Include/stm32g474xx.h регистры и биты конкретного чипа
        Source/Templates/     system/startup шаблоны
    STM32G4xx_HAL_Driver/
      Inc/                    HAL и LL заголовки
      Src/                    HAL исходники; LL в основном header-only
  Middlewares/                FreeRTOS, USB, FatFs и т.п., если выбраны
  USB_DEVICE/                 сгенерированный USB device stack, если нужен
  startup_stm32g474xx.s       таблица векторов и Reset_Handler
  STM32G474RETX_FLASH.ld      linker script Flash/RAM/CCM/стек/куча
  Debug/ или Release/        сгенерированная сборка CubeIDE
```

### `.ioc`

Файл конфигурации CubeMX: чип, пины, AF, тактовое дерево,
периферия, DMA, NVIC, middleware, настройки генерации. Это исходник
конфигурации, его коммитят. Но `.ioc` не заменяет схему платы и не
доказывает, что выбранные пины безопасны на реальном железе.

Код пользователя в сгенерированных файлах пишут между
`USER CODE BEGIN/END`, иначе повторная генерация CubeMX его сотрёт.
Свою логику лучше выносить в отдельные модули вне генерируемых файлов.

### `Core/Inc` и `Core/Src`

Приложение и сгенерированная инициализация. `main.c` обычно содержит
`HAL_Init()`, `SystemClock_Config()`, `MX_GPIO_Init()` и цикл или
создание задач FreeRTOS. `stm32g4xx_hal_msp.c` — низкоуровневая часть
HAL: включение тактов, GPIO AF, DMA и прерывания конкретной периферии.
`stm32g4xx_it.c` — имена обработчиков должны совпадать с таблицей
векторов startup.

### `Drivers/CMSIS`

- CMSIS Core: ядро Cortex-M4, NVIC, SysTick, intrinsics.
- CMSIS Device: `stm32g474xx.h` с адресами регистров, структурами
  периферии и битовыми масками. Это основа регистрового кода:
  `ADC1->CR`, `RCC->AHB2ENR`, `GPIOA->MODER`.
- System/startup templates: начальная инициализация и векторы.

### `Drivers/STM32G4xx_HAL_Driver`

HAL — состояние, handle, callbacks, блокирующие и IT/DMA API.
LL — тонкие inline-функции поверх регистров, в основном заголовки.
Включение HAL-модулей задаётся `stm32g4xx_hal_conf.h`; если модуль
выключен, его заголовок/исходник может не участвовать в сборке.
LL init-функции могут требовать `USE_FULL_LL_DRIVER`.

### Startup

`startup_stm32g474xx.s`: таблица векторов, начальный стек,
`Reset_Handler`, копирование `.data` из Flash в RAM, обнуление
`.bss`, вызов `SystemInit()`, конструкторов и `main()`. Неверный
startup или вектор прерывания даёт HardFault до пользовательского кода.

### Linker script

`STM32G474RETX_FLASH.ld` задаёт MEMORY: Flash, SRAM, CCMRAM,
адреса секций `.isr_vector`, `.text`, `.rodata`, `.data`, `.bss`,
кучу и стек. Для bootloader/OTA карта Flash меняется осознанно.
CCM нельзя бездумно отдавать DMA: у G474 DMA ходит в CCM через alias,
а не по базовому адресу CPU.

## Вариант Makefile/CMake без CubeIDE

```text
project/
  Makefile или CMakeLists.txt
  cmake/arm-none-eabi-gcc.cmake  toolchain file, если CMake
  Core/Inc, Core/Src
  Drivers/CMSIS, Drivers/STM32G4xx_HAL_Driver
  startup_stm32g474xx.s
  STM32G474RETX_FLASH.ld
  build/
    project.elf
    project.map
    project.bin
    project.hex
```

Makefile/CMake явно перечисляют исходники, include paths, defines
(`STM32G474xx`, `USE_HAL_DRIVER` при HAL), флаги Cortex-M4F,
linker script и библиотеки. Здесь нет магии CubeIDE: забыл исходник
HAL, startup или define — получил undefined reference или пустой образ.

## Артефакты сборки

- `.elf` — исполняемый файл с символами для отладчика.
- `.map` — куда линкер положил секции и символы, размеры Flash/RAM.
- `.bin` — сырой образ для записи по заданному адресу.
- `.hex` — Intel HEX с адресами.
- `.list`/`.lst` — дизассемблер, если генерируется.

## Как проходит сборка и прошивка

1. CubeMX по `.ioc` генерирует инициализацию и копирует драйверы.
2. `arm-none-eabi-gcc` компилирует Core, Drivers, middleware, startup.
3. Линкер по `.ld` собирает ELF и MAP, проверяет переполнение памяти.
4. `objcopy` делает BIN/HEX.
5. ST-LINK через SWD пишет Flash, сбрасывает чип и даёт отладку;
   CubeProgrammer/OpenOCD делают то же без IDE.

## Что коммитить

Коммитить: `.ioc`, Core, свои модули, startup, linker script,
Makefile/CMake, конфигурацию HAL, README, тесты. Драйверы CubeG4
коммитят или фиксируют версию пакета и способ получения; молча
смешивать версии HAL/CMSIS нельзя.

Не коммитить: `Debug/`, `Release/`, `build/`, объектники, ELF/BIN/HEX/MAP
как исходники, локальные пути IDE, секреты. Релизную прошивку хранят
артефактом с версией, адресом записи и контрольной суммой.
