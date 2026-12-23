# Firmware STM32 SABDA (SB-01)

Nucleo-F446RE di carrier board Mekpro Rev 3.0. Desain lengkap: [docs/desain_firmware_stm32.md](../../docs/desain_firmware_stm32.md).

## Status: tahap 1
- Link UART ke Pi (USART1 PA9/PA10, 230400 baud, DMA), protokol `AA 55 LEN ID SEQ PAYLOAD CRC16`.
- Failsafe 200 ms: tanpa frame valid, motor berhenti dan EN (PC8) LOW. Saat boot motor mati.
- `MOTOR_PWM` uji PWM per roda (±1000 permil) dengan durasi maks 5 s, berhenti sendiri.
- E-STOP latched sampai `ESTOP_RESET`.
- Encoder kiri (TIM2) dan kanan (TIM3, diperluas ke 32-bit), dikirim 50 Hz; STATUS 10 Hz.
- Debug printf 1 Hz di USART2 (Virtual COM ST-LINK, 115200).

LED LD2: kedip cepat = failsafe, kedip 1 Hz = normal, nyala terus = E-STOP.

## Build
Toolchain bawaan STM32CubeIDE 1.19 (arm-none-eabi-gcc 13.3 + make):

```sh
P=/c/ST/STM32CubeIDE_1.19.0/STM32CubeIDE/plugins
export PATH="$P/com.st.stm32cube.ide.mcu.externaltools.gnu-tools-for-stm32.13.3.rel1.win32_1.0.0.202411081344/tools/bin:$P/com.st.stm32cube.ide.mcu.externaltools.make.win32_2.2.0.202409170845/tools/bin:$PATH"
make
```

Atau di CubeIDE: *File → Import → C/C++ → Existing Code as Makefile Project*, toolchain "MCU ARM GCC".

## Flash
```sh
"/c/Program Files/STMicroelectronics/STM32Cube/STM32CubeProgrammer/bin/STM32_Programmer_CLI.exe" -c port=SWD -w build/sabda_stm32.elf -v -rst
```

**Uji pertama wajib dengan roda diangkat.**

## Struktur
- `App/` kode aplikasi (board, protocol, link, motor, encoder, app)
- `Core/` main, interrupt, konfigurasi HAL
- `Drivers/` HAL dan CMSIS resmi ST (STM32Cube FW_F4 V1.28.3)
- Protokol versi Python untuk Pi/laptop: [tools/sabda_proto.py](../../tools/sabda_proto.py)
