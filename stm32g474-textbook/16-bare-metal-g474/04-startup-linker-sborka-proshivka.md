# Startup, linker, сборка и прошивка

## Минимальный состав проекта

```text
project/
  Makefile или CMakeLists.txt
  linker/stm32g474re.ld
  startup/startup_stm32g474xx.s
  cmsis/                 заголовки ядра и stm32g474xx.h
  src/main.c
  src/board.c/.h         пины, частоты, безопасные состояния
  src/...                модули по смыслу
  build/                 .elf, .bin, .hex, .map
```

Startup и CMSIS берутся из официального STM32CubeG4/CMSIS под G474 и
фиксируются версией в проекте. Своя таблица векторов «по памяти» —
способ потерять обработчик или начальный стек.

## Что делает Reset_Handler

1. Ядро берёт MSP и адрес Reset_Handler из таблицы векторов.
2. Startup копирует `.data` из Flash в RAM.
3. Обнуляет `.bss`.
4. Вызывает `SystemInit()` при наличии: векторная таблица, FPU,
   базовая настройка, если она принята в проекте.
5. Вызывает конструкторы/инициализацию библиотеки, если используется.
6. Переходит в `main()`.

Если приложение лежит не с `0x08000000`, а после bootloader, линкер,
`VTOR`, карта слотов и прыжок bootloader должны совпадать. Это модуль
10, а не одна строчка в `main()`.

## Linker script и map-файл

Линкер задаёт области Flash/RAM/CCM и размещение секций:
`.isr_vector`, `.text`, `.rodata`, `.data`, `.bss`, стек/куча.
Для G474RE нельзя бездумно писать RAM 128 КиБ одним куском и класть
туда DMA-буферы: обычная SRAM и CCM имеют разные адреса и свойства.

После сборки смотри `.map`: размер кода, `.data/.bss`, кто съел Flash,
где лежат большие буферы и не уехал ли стек впритык к куче. Минимумы
`_Min_Heap_Size/_Min_Stack_Size` не доказывают, что стека хватает;
нужны watermark/заполнение стека и проверка худшего пути.

## Сборка arm-none-eabi

Суть команд одна и в Makefile, и в CMake:

```sh
arm-none-eabi-gcc -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 \
  -mfloat-abi=hard -O2 -g3 -Wall -Wextra \
  -DSTM32G474xx -Icmsis -Isrc -c src/main.c -o build/main.o

arm-none-eabi-gcc build/*.o startup/startup_stm32g474xx.s \
  -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard \
  -T linker/stm32g474re.ld -Wl,-Map=build/firmware.map \
  --specs=nano.specs --specs=nosys.specs -o build/firmware.elf

arm-none-eabi-objcopy -O binary build/firmware.elf build/firmware.bin
arm-none-eabi-size build/firmware.elf
```

Флаги FPU/float ABI должны совпадать у всех объектных файлов и
библиотек. `printf` с float, `malloc` и C++ исключения/конструкторы
подключаются осознанно: размер и поведение при нехватке памяти
проверяются, а не обнаруживаются на плате.

## Прошивка и отладка

Варианты:

- OpenOCD + ST-Link: записать ELF/bin по адресу, verify, reset.
- STM32CubeProgrammer CLI/GUI: запись, чтение option bytes, проверка.
- Заводской system bootloader по интерфейсам из AN2606, если плата и
  BOOT0 позволяют; это не то же самое, что свой bootloader приложения.

Пример OpenOCD по смыслу, точная конфигурация зависит от платы:

```sh
openocd -f interface/stlink.cfg -f target/stm32g4x.cfg \
  -c "program build/firmware.elf verify reset exit"
```

Перед записью: правильный чип, адрес образа, питание, SWD не занят
другой функцией, RDP/option bytes не превратят плату в кирпич для
твоего сценария восстановления. После записи: verify, reset, лог
причины сброса и первая проверка безопасных выходов.

## Проверка bare-metal проекта

1. Чистая сборка с нуля одной командой.
2. `size` и map-файл без сюрпризов.
3. Прошивка и verify.
4. Breakpoint в Reset_Handler/main или лог старта.
5. Измеренные частоты, ADC на известных напряжениях, PWM осциллографом.
6. HardFault/ошибки периферии не маскируются пустым Default_Handler.
