# Desain Firmware STM32 — Robot SABDA (SB-01)

Status: **DRAF v1 — menunggu persetujuan & jawaban pertanyaan (bagian 8) sebelum coding.**
Tanggal: 2026-12-24
Board: STM32 Nucleo-64 **F446RE** (Cortex-M4F, 180 MHz, 512 KB flash, 128 KB RAM)
Toolchain: STM32CubeIDE + HAL, **bare-metal** (tanpa RTOS) dengan scheduler berbasis waktu

---

## 1. Tugas firmware
| Fungsi | Detail |
|---|---|
| Motor | 2× BTS7960, PWM 20 kHz (TIM1 & TIM12), arah lewat RPWM/LPWM, satu pin EN bersama (PC8) |
| Encoder | 2 roda, quadrature mode encoder hardware: TIM2 (32-bit) & TIM3 (16-bit, diperluas di software) |
| Ultrasonic | 5× HC-SR04, ditembak bergiliran, echo diukur dengan input capture TIM4 CH1–4 & TIM8 CH2 |
| IMU | BNO055 via I2C2, nilai mentah + orientasi |
| Link Pi | USART1 (PA9 TX, PA10 RX), protokol biner + CRC16 |
| Debug | USART2 (PA2/PA3) = Virtual COM ST-Link via kabel USB Nucleo |
| Failsafe | Tidak ada frame valid **200 ms** → motor berhenti |
| Kalibrasi | Disimpan di **flash** (sektor 7) dengan magic + CRC |

---

## 2. Pembagian pin — MENGIKUTI PCB carrier board

Sumber: `PCB_Build_Reference_Mekpro.txt` Rev 3.0 (24 Nov 2026), bagian E. Wiring PCB adalah acuan; desain usulan v1 dibatalkan.

| Fungsi | Pin | Periferal / AF | CN Nucleo | Catatan |
|---|---|---|---|---|
| UART TX → Pi | PA9 | USART1_TX AF7 | CN10-21 | R 33 Ω seri → Pi GPIO15 (RXD) |
| UART RX ← Pi | PA10 | USART1_RX AF7 | CN10-33 | R 33 Ω seri ← Pi GPIO14 (TXD) |
| Motor 1 RPWM | PA8 | TIM1_CH1 AF1 | CN10-23 | Timer advanced (APB2, 180 MHz) → perlu MOE |
| Motor 1 LPWM | PA11 | TIM1_CH4 AF1 | CN10-14 | |
| Motor 2 RPWM | PB14 | TIM12_CH1 AF9 | CN10-28 | APB1 (timer clock 90 MHz) |
| Motor 2 LPWM | PB15 | TIM12_CH2 AF9 | CN10-26 | |
| MOTOR EN (4× R_EN/L_EN) | PC8 | GPIO out | CN10-2 | R 10k pull-down → default driver OFF |
| Encoder 1 A/B | PA0 / PA1 | TIM2_CH1/2 AF1 | CN7-28/30 | 32-bit, pull-up 10k ke 3,3 V |
| Encoder 2 A/B | PA6 / PA7 | TIM3_CH1/2 AF2 | CN10-13/15 | **16-bit** → diperluas ke 32-bit di software |
| TRIG 1..5 | PC0, PC1, PC2, PC3, PC4 | GPIO out | CN7-38/36/35/37, CN10-34 | |
| ECHO 1..4 | PB6, PB7, PB8, PB9 | TIM4_CH1–4 AF2 (input capture) | CN10-17, CN7-21, CN10-3, CN10-5 | Lewat pembagi 1k/2k (5 V → 3,33 V) |
| ECHO 5 | PC7 | TIM8_CH2 AF3 (input capture) | CN10-19 | Pembagi 1k/2k |
| BNO055 SCL / SDA | PB10 / PC12 | I2C2 AF4 | CN10-25 / CN7-3 | Alamat 0x28, pull-up 4,7k |
| ADC tegangan bus | PA4 | ADC1_IN4 | CN7-32 | Rasio 1/11 + zener 3,3 V. Tidak dimonitor di web (sudah ada LVD); dibaca sebagai info saja (lihat pertanyaan) |
| Debug | PA2 / PA3 | USART2 (VCP ST-Link) | — | Tidak dipakai PCB |
| LED status | PA5 | GPIO (LD2) | — | |

Pin yang tidak boleh dipakai: PA2/PA3 (VCP), PA5 (LD2), PA13/PA14 (SWD), PC13 (B1).

**Bukan di STM32 (dikendalikan Raspberry Pi):**
| Fungsi | Hubungan | Konsekuensi |
|---|---|---|
| Servo pan-tilt (2×) | **PCA9685** di I2C1 Pi (GPIO2/3) | Kontrol & kalibrasi servo dilakukan di Pi, bukan STM32 |
| Speaker | PCM5102 I2S (GPIO18/19/21) → XH-A232 | Perlu overlay I2S di `config.txt` Pi (aturan 2) |
| LIDAR | CP2102 → USB Pi | — |

### 2.1 Verifikasi pinout (2026-12-24)
Sumber: database MCU STM32CubeMX 6.15 (`db/mcu/STM32F446R(C-E)Tx.xml`, LQFP64) dan datasheet **DS10693 Rev 11**.

| Klaim | Hasil | Sumber |
|---|---|---|
| TIM1_CH1 PA8, TIM1_CH4 PA11, TIM12_CH1/2 PB14/PB15, TIM2_CH1/2 PA0/PA1, TIM3_CH1/2 PA6/PA7, TIM4_CH1–4 PB6–PB9, TIM8_CH2 PC7, I2C2 PB10/PC12, ADC1_IN4 PA4, USART1 PA9/PA10; PC0–PC4, PC8 tersedia | **24/24 cocok** | CubeMX DB |
| PB11 di LQFP64 | Tidak ada (karena itu SDA di PC12) | CubeMX DB |
| Arti FT | 5 V tolerant I/O | DS10693 Table 9, hal. 45 |
| V_IN maks pin FT | 5,5 V (2 V ≤ VDD ≤ 3,6 V); pull-up/down internal harus mati agar tahan > VDD+0,3 V | DS10693 Table 16 + catatan 7, hal. 76 |

Echo HC-SR04 sudah lewat pembagi 1k/2k (≈3,33 V), jadi toleransi 5 V tidak diandalkan.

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
| 0x86 | CALIB_DATA | atas permintaan | semua nilai kalibrasi |
| 0x8F | ACK | per perintah | `uint8 msg_id, uint8 seq, uint8 result` |

### 3.3 Nilai kalibrasi di flash
| Key | Nilai | Default |
|---|---|---|
| 0x01 | Faktor PWM roda kiri (penyamaan kiri–kanan) | 1.000 |
| 0x02 | Faktor PWM roda kanan | 1.000 |
| 0x03 | Meter per tick roda kiri | dari PPR × gear × diameter |
| 0x04 | Meter per tick roda kanan | |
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
    ├── ultrasonic.c/.h          # TRIG bergiliran, input capture TIM4/TIM8
    ├── bno055.c/.h              # driver I2C BNO055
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
| 2 | HC-SR04 ×5, BNO055 | Ya |
| 3 | Kalibrasi di flash, PID kecepatan roda (`CMD_WHEEL`), IWDG | Ya |

---

## 7. Sisi Raspberry Pi (dicatat untuk nanti, BUKAN sekarang)
Menurut PCB, STM32 tersambung ke **GPIO14/15** Pi (pin 8 & 10). Semua butir di bawah menyentuh file boot → wajib persetujuan terpisah (aturan 2):
- UART: hapus `console=serial0,115200` dari `cmdline.txt` (kalau tidak, login console Linux akan berbicara ke STM32), pastikan `enable_uart=1` di `config.txt` (sudah ada di image Ubuntu), lalu cek nama device (`/dev/ttyAMA0` / `/dev/serial0`).
- PCA9685 (servo): I2C1 GPIO2/3, `dtparam=i2c_arm=on` (sudah ada di `config.txt` Ubuntu).
- PCM5102 (speaker): overlay I2S DAC di `config.txt` (mis. `dtoverlay=hifiberry-dac`); dicek di dokumentasi Pi 5 saat tugas audio.
- Saat uji awal tanpa Pi: modul USB-TTL di laptop → PA9/PA10 (lepas kabel ke Pi dulu).

---

## 8. Keputusan (dijawab 2026-12-24)
| Hal | Keputusan |
|---|---|
| Kalibrasi servo | Disimpan di **Pi** (YAML, ikut Git), karena servo ada di PCA9685 milik Pi |
| Kalibrasi motor & encoder | Disimpan di **flash STM32** |
| Servo | **MG996R** ×2, fungsi pan-tilt kamera. ⚠️ Stall MG996R bisa ~2,5 A per servo di rail 5 V yang sama dengan STM32/sensor (PCB J2) → disarankan buck terpisah untuk V+ servo |
| Motor | **PG36** (planetary 36 mm + encoder). Rasio & PPR tergantung varian → **diukur** di uji motor tahap 2 (tick per 1 putaran roda), lalu disimpan sebagai meter/tick per roda |
| Penyamaan kiri–kanan | Keduanya: faktor PWM per roda **dan** meter/tick per roda |
| ADC PA4 | **Diabaikan** (tidak diinisialisasi) |
| Baudrate | 230400 (boleh diturunkan ke 115200 kalau bermasalah) |
| Speaker | Mono; nada tes + file WAV |
| ROS_DOMAIN_ID | 17 (dipasang di Pi saat online) |

Data yang masih perlu: diameter roda & jarak antar roda (untuk odometri), tegangan suplai encoder PG36 & jenis output (push-pull/open-collector).
