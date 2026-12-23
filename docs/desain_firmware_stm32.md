# Desain Firmware STM32 — Robot SABDA (SB-01)

Status: **DRAF v1 — menunggu persetujuan & jawaban pertanyaan (bagian 8) sebelum coding.**
Tanggal: 2026-12-24
Board: STM32 Nucleo-64 **F446RE** (Cortex-M4F, 180 MHz, 512 KB flash, 128 KB RAM)
Toolchain: STM32CubeIDE + HAL, **bare-metal** (tanpa RTOS) dengan scheduler berbasis waktu

---

## 1. Tugas firmware
| Fungsi | Detail |
|---|---|
| Motor | 2× BTS7960, PWM 20 kHz (tidak terdengar), arah lewat RPWM/LPWM |
| Encoder | 2 roda, quadrature, timer hardware 32-bit (tidak ada pulsa hilang) |
| Ultrasonic | 5× HC-SR04, ditembak bergiliran (hindari crosstalk) |
| IMU | BNO055 via I2C2, nilai mentah + orientasi |
| Servo | Pan-tilt kamera, PWM 50 Hz |
| Link Pi | USART1 (PA9 TX, PA10 RX), protokol biner + CRC16 |
| Debug | USART2 (PA2/PA3) = Virtual COM ST-Link via kabel USB Nucleo |
| Failsafe | Tidak ada frame valid **200 ms** → motor berhenti |
| Kalibrasi | Disimpan di **flash** (sektor 7) dengan magic + CRC |

---

## 2. Usulan pembagian pin (WAJIB dicocokkan dengan wiring sebenarnya)

> Dipilih supaya tidak bentrok dengan pin bawaan Nucleo: PA2/PA3 (VCP ST-Link), PA5 (LED LD2), PC13 (tombol B1), PA13/PA14 (SWD).

| Fungsi | Pin | Periferal | Catatan |
|---|---|---|---|
| UART ke Pi TX | **PA9** | USART1_TX | Sesuai CLAUDE.md |
| UART ke Pi RX | **PA10** | USART1_RX | Sesuai CLAUDE.md |
| Debug VCP | PA2 / PA3 | USART2 | Lewat USB Nucleo, tanpa kabel tambahan |
| Motor kiri RPWM | PB6 | TIM4_CH1 | 20 kHz |
| Motor kiri LPWM | PB7 | TIM4_CH2 | |
| Motor kanan RPWM | PB8 | TIM4_CH3 | |
| Motor kanan LPWM | PB9 | TIM4_CH4 | |
| BTS7960 kiri R_EN+L_EN | PC0 | GPIO out | Disatukan; LOW = driver mati (failsafe) |
| BTS7960 kanan R_EN+L_EN | PC1 | GPIO out | |
| Encoder kiri A / B | PA0 / PA1 | TIM5_CH1/CH2 (32-bit) | Mode encoder |
| Encoder kanan A / B | PA15 / PB3 | TIM2_CH1/CH2 (32-bit) | PB3 juga SWO (tidak dipakai) |
| BNO055 SCL / SDA | PB10 / PC12 | I2C2 | F446RE LQFP64 tidak punya PB11; 400 kHz |
| Servo pan | PA6 | TIM3_CH1 | 50 Hz |
| Servo tilt | PA7 | TIM3_CH2 | 50 Hz |
| HC-SR04 TRIG ×5 | PC2, PC3, PC4, PC5, PC6 | GPIO out | Depan, depan-kanan, depan-kiri, samping-kanan, samping-kiri |
| HC-SR04 ECHO ×5 | PB12, PB13, PB14, PB15, PC8 | EXTI | Pin 5V-tolerant (FT); pembagi tegangan tetap disarankan |
| Timer µs ultrasonic | — | TIM6 (1 MHz) | Ukur lebar pulsa echo |
| LED status | PA5 | GPIO (LD2) | Pola kedip = status |

### 2.1 Verifikasi pinout (2026-12-24)
Sumber: database MCU STM32CubeMX 6.15 (`db/mcu/STM32F446R(C-E)Tx.xml`, LQFP64) dan datasheet **DS10693 Rev 11** (Mei 2026).

| Klaim | Hasil | Sumber |
|---|---|---|
| Fungsi alternatif: TIM4_CH1–4 di PB6–PB9; TIM5_CH1/2 di PA0/PA1; TIM2_CH1/2 di PA15/PB3; I2C2_SCL di PB10, I2C2_SDA di PC12 (juga PB3); TIM3_CH1/2 di PA6/PA7; USART1 TX/RX di PA9/PA10; USART2 di PA2/PA3 | Semua **cocok** | CubeMX DB |
| PB11 di LQFP64 | **Tidak ada** | CubeMX DB (pin tidak terdaftar) |
| Pin ECHO PB12, PB13, PB14, PB15, PC8 | I/O **FT** (5 V tolerant) | DS10693 Table 10, hal. 51–52 |
| PA9, PA10, PB10, PC12, PA0, PA15, PB3, PC0 | I/O FT | DS10693 Table 10, hal. 47–54 |
| PC6 | I/O **FTf** (5 V tolerant, I2C FM+) | DS10693 Table 10, hal. 52 |
| Arti FT | "5 V tolerant I/O" | DS10693 Table 9 (legenda), hal. 45 |
| V_IN maks pin FT | **5,5 V** pada 2 V ≤ VDD ≤ 3,6 V (min −0,3 V); 5,2 V jika 1,7 V ≤ VDD < 2 V | DS10693 Table 16 *General operating conditions*, hal. 76 |
| Syarat agar tahan > VDD+0,3 V | **Pull-up/pull-down internal harus dimatikan** | DS10693 Table 16, catatan 7 |

Konsekuensi untuk firmware: pin ECHO HC-SR04 dikonfigurasi **EXTI tanpa pull (`GPIO_NOPULL`)**. Echo 5 V boleh langsung ke pin FT, tetapi pembagi tegangan tetap disarankan sebagai margin. PC2 dipakai sebagai output TRIG, jadi toleransi 5 V-nya tidak relevan.

---

## 3. Protokol UART Pi ↔ STM32

- Fisik: UART 3,3 V, **230400** baud 8N1 (usul; cukup untuk telemetri ~50 Hz dengan cadangan besar).
- Frame:
```
| 0xAA | 0x55 | LEN | MSG_ID | SEQ | PAYLOAD (LEN byte) | CRC16 (LE) |
```
  - `LEN` = panjang payload (0–250)
  - `CRC16-CCITT` (poly 0x1021, init 0xFFFF) dihitung dari `LEN` sampai akhir payload
  - Little-endian; float = IEEE-754 32-bit
- Frame dengan CRC salah dibuang dan dihitung di statistik error.

### 3.1 Pi → STM32
| ID | Nama | Payload | Keterangan |
|---|---|---|---|
| 0x01 | HEARTBEAT | — | ≥ 20 Hz; menjaga failsafe tetap tidak aktif |
| 0x10 | CMD_WHEEL | `float v_left, v_right` (m/s) | Untuk Nav2/teleop (tahap 3, PID kecepatan) |
| 0x11 | MOTOR_PWM | `int16 left_pm, right_pm` (‰, −1000…1000), `uint16 duration_ms` | Uji motor; berhenti otomatis setelah durasi |
| 0x20 | SERVO_SET | `uint16 pan_us, tilt_us` | Dibatasi min/max hasil kalibrasi |
| 0x30 | CALIB_SET | `uint8 key`, `float value` | Ubah nilai kalibrasi di RAM |
| 0x31 | CALIB_SAVE | — | Tulis ke flash (hanya saat motor berhenti) |
| 0x32 | CALIB_GET | — | Minta semua nilai kalibrasi |
| 0x33 | ENC_RESET | — | Nolkan hitungan encoder |
| 0x40 | ESTOP | — | Latched: motor mati sampai reset |
| 0x41 | ESTOP_RESET | — | |

### 3.2 STM32 → Pi
| ID | Nama | Laju | Payload |
|---|---|---|---|
| 0x81 | STATUS | 10 Hz | flags (failsafe, estop, imu_ok, calib_loaded), jumlah error CRC, uptime_ms |
| 0x82 | ENCODER | 50 Hz | `int32 ticks_left, ticks_right`, `uint32 t_ms` |
| 0x83 | IMU | 50 Hz | quaternion, gyro, accel, mag (mentah), status kalibrasi BNO055 (sys/gyro/acc/mag 0–3) |
| 0x84 | ULTRASONIC | tiap siklus | `uint16 mm[5]` (0xFFFF = timeout) |
| 0x85 | SERVO_STATE | 10 Hz | `uint16 pan_us, tilt_us` |
| 0x86 | CALIB_DATA | atas permintaan | semua nilai kalibrasi |
| 0x8F | ACK | per perintah | `uint8 msg_id, uint8 seq, uint8 result` |

### 3.3 Nilai kalibrasi di flash
| Key | Nilai | Default |
|---|---|---|
| 0x01 | Faktor PWM roda kiri (penyamaan kiri–kanan) | 1.000 |
| 0x02 | Faktor PWM roda kanan | 1.000 |
| 0x03 | Meter per tick roda kiri | dari PPR × gear × diameter |
| 0x04 | Meter per tick roda kanan | |
| 0x10–0x12 | Servo pan: min / tengah / max (µs) | 1000 / 1500 / 2000 |
| 0x13–0x15 | Servo tilt: min / tengah / max (µs) | 1000 / 1500 / 2000 |
| 0x20 | Offset kalibrasi BNO055 (22 byte) | — |

Catatan: hapus sektor flash F446 memakan ~1–2 detik dan CPU tertahan → `CALIB_SAVE` **ditolak jika motor sedang jalan**.

---

## 4. Failsafe di firmware
1. Tidak ada frame valid (CRC benar) selama **200 ms** → PWM 0 dan EN LOW, flag `failsafe` = 1.
2. `MOTOR_PWM` punya batas `duration_ms` (maks 5000 ms).
3. `ESTOP` → latched sampai `ESTOP_RESET`.
4. Saat boot, motor mati sampai ada heartbeat pertama.
5. Independent watchdog (IWDG) ~500 ms: firmware hang → MCU reset → motor mati.

---

## 5. Struktur kode
```
firmware/sabda_stm32/            # proyek STM32CubeIDE (.ioc + Core/)
├── sabda_stm32.ioc
├── Core/Src/main.c              # hanya init + panggil app_loop()
└── App/
    ├── app.c/.h                 # scheduler: 1 kHz tick → tugas 50/20/10 Hz
    ├── protocol.c/.h            # parser frame, CRC16, encode/decode pesan
    ├── motor.c/.h               # PWM BTS7960, EN, batas duty
    ├── encoder.c/.h             # TIM2/TIM5 mode encoder
    ├── ultrasonic.c/.h          # TRIG bergiliran, EXTI + TIM6
    ├── bno055.c/.h              # driver I2C BNO055
    ├── servo.c/.h               # TIM3 50 Hz, batas dari kalibrasi
    ├── calib.c/.h               # simpan/baca flash sektor 7 + CRC
    ├── safety.c/.h              # failsafe 200 ms, E-STOP, IWDG
    └── debug.c/.h               # printf ke USART2 (VCP)
tools/stm32_cli.py               # skrip Python di laptop: uji protokol via USB-TTL / VCP
```
Kode aplikasi dipisah di `App/` supaya tidak tertimpa saat CubeMX regenerate kode.

---

## 6. Tahapan pengerjaan
| Tahap | Isi | Bisa diuji tanpa Pi? |
|---|---|---|
| 1 | Proyek CubeIDE, clock 180 MHz, debug VCP, protokol + CRC, heartbeat & failsafe, motor PWM, encoder, STATUS/ENCODER | Ya — `tools/stm32_cli.py` lewat USB-TTL ke PA9/PA10 |
| 2 | HC-SR04 ×5, BNO055, servo pan-tilt | Ya |
| 3 | Kalibrasi di flash, PID kecepatan roda (`CMD_WHEEL`), IWDG | Ya |

---

## 7. Sisi Raspberry Pi (dicatat untuk nanti, BUKAN sekarang)
- Jika STM32 disambung ke GPIO14/15 Pi: perlu menonaktifkan serial console (`console=serial0,115200` di `cmdline.txt`) dan memastikan `enable_uart=1` → menyentuh file boot, wajib persetujuan terpisah (aturan 2).
- Alternatif: STM32 USART1 → modul USB-TTL → USB Pi (tanpa mengubah file boot).

---

## 8. Pertanyaan
Lihat percakapan; jawaban akan disalin ke sini.
