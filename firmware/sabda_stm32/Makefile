# Firmware SABDA (SB-01) - Nucleo-F446RE
# Build : make            (butuh arm-none-eabi-gcc di PATH, mis. dari STM32CubeIDE)
# Flash : make flash      (butuh STM32_Programmer_CLI)

TARGET  := sabda_stm32
BUILD   := build

PREFIX  := arm-none-eabi-
CC      := $(PREFIX)gcc
AS      := $(PREFIX)gcc -x assembler-with-cpp
CP      := $(PREFIX)objcopy
SZ      := $(PREFIX)size

C_SRC := $(wildcard Core/Src/*.c) $(wildcard App/*.c) \
         $(wildcard Drivers/STM32F4xx_HAL_Driver/Src/*.c)
ASM_SRC := Startup/startup_stm32f446retx.s

MCU  := -mcpu=cortex-m4 -mthumb -mfpu=fpv4-sp-d16 -mfloat-abi=hard
DEFS := -DSTM32F446xx -DUSE_HAL_DRIVER
INCS := -ICore/Inc -IApp -IDrivers/CMSIS/Include \
        -IDrivers/CMSIS/Device/ST/STM32F4xx/Include \
        -IDrivers/STM32F4xx_HAL_Driver/Inc

CFLAGS  := $(MCU) $(DEFS) $(INCS) -Os -g3 -std=gnu11 -Wall -Wextra -Wno-unused-parameter \
           -ffunction-sections -fdata-sections -MMD -MP
ASFLAGS := $(MCU) -g3
LDFLAGS := $(MCU) -TSTM32F446RETX_FLASH.ld --specs=nano.specs --specs=nosys.specs \
           -Wl,--gc-sections -Wl,-Map=$(BUILD)/$(TARGET).map -Wl,--print-memory-usage

OBJS := $(addprefix $(BUILD)/,$(C_SRC:.c=.o)) $(addprefix $(BUILD)/,$(ASM_SRC:.s=.o))

all: $(BUILD)/$(TARGET).elf $(BUILD)/$(TARGET).hex $(BUILD)/$(TARGET).bin
	$(SZ) $(BUILD)/$(TARGET).elf

$(BUILD)/%.o: %.c
	@mkdir -p $(dir $@)
	$(CC) -c $(CFLAGS) $< -o $@

$(BUILD)/%.o: %.s
	@mkdir -p $(dir $@)
	$(AS) -c $(ASFLAGS) $< -o $@

$(BUILD)/$(TARGET).elf: $(OBJS)
	$(CC) $(OBJS) $(LDFLAGS) -o $@

$(BUILD)/%.hex: $(BUILD)/%.elf
	$(CP) -O ihex $< $@

$(BUILD)/%.bin: $(BUILD)/%.elf
	$(CP) -O binary -S $< $@

flash: $(BUILD)/$(TARGET).elf
	STM32_Programmer_CLI -c port=SWD -w $< -v -rst

# ---- Lewat Raspberry Pi (Nucleo dicolok ke USB Pi, OpenOCD di Pi) ----
PI      ?= asad@sabda
OCD_CFG := -f board/st_nucleo_f4.cfg

# Build di laptop, kirim ELF ke Pi, flash + verifikasi + reset
flash-pi: $(BUILD)/$(TARGET).elf
	scp $< $(PI):/tmp/$(TARGET).elf
	ssh $(PI) 'openocd $(OCD_CFG) -c "program /tmp/$(TARGET).elf verify reset exit"'

# GDB server di Pi, hanya di alamat Tailscale (port 3333). Biarkan jalan selama debug.
debug-server-pi:
	ssh -t $(PI) 'openocd $(OCD_CFG) -c "bindto $$(tailscale ip -4)"'

# Log debug USART2 (ST-LINK VCP) dibaca di Pi. Keluar: Ctrl+]
serial-pi:
	ssh -t $(PI) 'python3 -m serial.tools.miniterm --raw /dev/ttyACM0 115200'

clean:
	rm -rf $(BUILD)

-include $(OBJS:.o=.d)
.PHONY: all flash clean flash-pi debug-server-pi serial-pi
