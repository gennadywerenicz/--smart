# Сборка: make        (нужен arm-none-eabi-gcc)
# Прошивка: make flash (нужен st-flash из stlink-tools, через ST-LINK/SWD)
TARGET = isolation-indicator
CC = arm-none-eabi-gcc
CFLAGS = -mcpu=cortex-m0plus -mthumb -Os -Wall -Wextra -ffunction-sections \
         -fdata-sections -nostdlib -ICore/Inc
LDFLAGS = -T STM32G031K8TX_FLASH.ld -Wl,--gc-sections -nostdlib -lgcc
SRC = Core/Src/main.c Core/Src/board.c Core/Src/iso_eval.c startup_stm32g031.s
all: $(TARGET).elf $(TARGET).bin
	arm-none-eabi-size $(TARGET).elf
$(TARGET).elf: $(SRC)
	$(CC) $(CFLAGS) $(SRC) $(LDFLAGS) -o $@
$(TARGET).bin: $(TARGET).elf
	arm-none-eabi-objcopy -O binary $< $@
flash: $(TARGET).bin
	st-flash write $(TARGET).bin 0x08000000
clean:
	rm -f $(TARGET).elf $(TARGET).bin
