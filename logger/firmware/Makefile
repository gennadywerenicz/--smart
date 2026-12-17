# ЛОГГЕР: сборка arm-none-eabi-gcc. make, make flash (st-flash/openocd)
TARGET = logger
BUILD = build
CPU = -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard
C_SOURCES = $(wildcard Core/Src/*.c) \
  $(wildcard Drivers/STM32G4xx_HAL_Driver/Src/*.c) \
  $(wildcard Drivers/STM32_USB_Device_Library/Core/Src/*.c) \
  $(wildcard Drivers/STM32_USB_Device_Library/Class/CDC/Src/*.c) \
  USB_DEVICE/App/usbd_desc.c USB_DEVICE/Target/usbd_conf.c \
  Drivers/CMSIS/Device/ST/STM32G4xx/Source/system_stm32g4xx.c
ASM_SOURCES = startup_stm32g474xx.s
C_INCLUDES = -ICore/Inc -IUSB_DEVICE/App -IUSB_DEVICE/Target \
  -IDrivers/STM32G4xx_HAL_Driver/Inc \
  -IDrivers/STM32_USB_Device_Library/Core/Inc \
  -IDrivers/STM32_USB_Device_Library/Class/CDC/Inc \
  -IDrivers/CMSIS/Device/ST/STM32G4xx/Include \
  -IDrivers/CMSIS/Core/Include
CFLAGS = $(CPU) -DUSE_HAL_DRIVER -DSTM32G474xx $(C_INCLUDES) \
  -O2 -Wall -Wextra -ffunction-sections -fdata-sections -std=c11
LDFLAGS = $(CPU) -TSTM32G474RETX_FLASH.ld --specs=nano.specs \
  --specs=nosys.specs -Wl,--gc-sections -Wl,-Map=$(BUILD)/$(TARGET).map -lm
OBJECTS = $(addprefix $(BUILD)/,$(notdir $(C_SOURCES:.c=.o)))
vpath %.c $(sort $(dir $(C_SOURCES)))
all: $(BUILD)/$(TARGET).elf $(BUILD)/$(TARGET).bin
$(BUILD)/%.o: %.c | $(BUILD)
	arm-none-eabi-gcc -c $(CFLAGS) $< -o $@
$(BUILD)/startup.o: $(ASM_SOURCES) | $(BUILD)
	arm-none-eabi-gcc -c $(CPU) $< -o $@
$(BUILD)/$(TARGET).elf: $(OBJECTS) $(BUILD)/startup.o
	arm-none-eabi-gcc $(OBJECTS) $(BUILD)/startup.o $(LDFLAGS) -o $@
	arm-none-eabi-size $@
$(BUILD)/$(TARGET).bin: $(BUILD)/$(TARGET).elf
	arm-none-eabi-objcopy -O binary $< $@
$(BUILD):
	mkdir -p $@
clean:
	rm -rf $(BUILD)
flash: $(BUILD)/$(TARGET).bin
	st-flash write $< 0x08000000
.PHONY: all clean flash
