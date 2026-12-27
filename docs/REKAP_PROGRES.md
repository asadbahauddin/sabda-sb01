# Rekap Progres Robot SABDA (SB-01)

Diperbarui: 25 Desember 2026. Detail teknis tiap langkah ada di [LOG_SETUP.md](../LOG_SETUP.md).

Keterangan: ✅ selesai & terverifikasi · 🟡 sebagian / perlu dicek · ❌ belum · 🔧 butuh tindakan di hardware

---

## 1. Raspberry Pi 5 & sistem

| Item | Status | Catatan |
|---|---|---|
| Boot dari SSD (USB) | ✅ | SD card berisi Raspberry Pi OS sebagai cadangan/rollback |
| `apt upgrade` + kernel terbaru | ✅ | |
| Kipas selalu penuh sejak boot | ✅ | |
| Pi mati sendiri | ✅ | Penyebab: konsol serial di GPIO14/15 (UART ke STM32) memicu SysRq. Konsol dilepas |
| Power save WiFi dimatikan | ✅ | |
| Tailscale (alamat tetap `sabda`) | ✅ | Laptop & HP satu tailnet: `http://sabda:8080` |
| ROS2 Jazzy + Nav2, slam_toolbox, robot_localization, foxglove-bridge | ✅ | `ROS_DOMAIN_ID=17` |
| zram, tmux, workspace `~/sabda_ws` | ✅ | |
| Daya Pi | 🟡 | Pi sempat mati karena under-voltage (72 kali) saat uji LLM. Sesi terakhir normal (≥5,10 V). Dipantau di Dashboard |

## 2. Firmware STM32 (Nucleo F446RE)

| Item | Status | Catatan |
|---|---|---|
| Tahap 1: UART ke Pi, heartbeat, failsafe 200 ms, PWM motor, encoder | ✅ | Ter-flash |
| Tahap 2: BNO055 + 5× HC-SR04 | 🟡 | Kode ter-flash; sensor belum terbukti di hardware |
| Flash & debug lewat Pi (OpenOCD, VS Code) | ✅ | `make flash-pi`; laptop tidak perlu kabel |
| Link Pi → STM32 | ✅ | Sempat banyak frame rusak; terakhir 0 CRC error |
| Link STM32 → Pi | ✅ | 0 CRC error |
| Tahap 3: kalibrasi tersimpan di flash, PID roda, watchdog (IWDG) | ❌ | |

## 3. Sensor & aktuator

| Item | Status | Catatan |
|---|---|---|
| BNO055 | 🔧 | **Rusak, harus diganti.** Tidak menjawab di I2C (STM32 & Pi, semua posisi kabel/mode) maupun UART |
| Ultrasonic HC-SR04 | 🟡 | Baru 1 sensor terpasang dan belum terbaca. Temuan: pin TRIG terbaca di **PC1 (US2)**, bukan PC0 (US1) — cek konektor/jalur PCB |
| PCA9685 (servo) | ✅ | Terdeteksi sehat di 0x40 (setelah kebocoran V+ → 3,3 V diperbaiki). **Tidak perlu diganti** |
| Servo pan-tilt MG996R (CH0 tilt/pitch, CH1 pan/yaw) | 🟡 | Belum dicoba bergerak; coba dari tab Servo |
| Motor + encoder | ❌ | Uji ditunda sampai board masuk robot (roda diangkat dulu) |
| YDLIDAR X2 | 🟡 | Driver terpasang & udev siap (`/dev/ydlidar`); belum diuji karena LIDAR belum disambung. 5 V LIDAR dari PCB |
| Speaker (PCM5102) | ❌ | Perlu overlay I2S di `config.txt` (butuh persetujuan) |
| Kamera USB | ❌ | |
| Mic USB | ❌ | |
| Kebocoran V+ PCA9685 ke rail 3,3 V | ✅ | Penyebab sudah ditemukan & diperbaiki (dilaporkan pengguna) |

## 4. Web uji & kalibrasi (`http://sabda:8080`)

| Item | Status | Catatan |
|---|---|---|
| Login, jalan otomatis saat boot (service `sabda-web`) | ✅ | |
| Dashboard: suhu Pi, kipas, throttling, CPU/RAM, status STM32 | ✅ | |
| Tombol Restart & Matikan Pi | ✅ | Keduanya teruji. Matikan juga mengirim E-STOP ke STM32 |
| Tab Sensor: BNO055 & ultrasonic | 🟡 | Tampilan siap; datanya menunggu sensor beres |
| Tab Uji Motor: tahan-untuk-jalan, W/A/S/D, slider PWM, encoder, E-STOP | 🟡 | Siap; belum diuji dengan motor |
| Tab Servo: slider sudut, Tengah, Lepas, kalibrasi pulsa | 🟡 | Siap; PCA9685 sudah terdeteksi, tinggal dicoba |
| Tab Speaker, Navigasi & Log | ❌ | |
| Ganti password web ke yang lebih kuat | 🔧 | Disarankan sebelum dipakai di tempat umum |

## 5. Navigasi & suara (inti skripsi)

| Item | Status | Catatan |
|---|---|---|
| Ollama + Qwen2.5 1.5B (Q4_K_M) | ✅ | Jalan di Pi: ~3–4 s per perintah, ~7 token/s. Uji awal 5/7 benar (`tools/uji_nlu_llm.py`) |
| Prompt NLU v2 (few-shot, JSON schema, verifikasi tujuan) | ✅ | 30/30 pada set uji teks (v1: 20/30), median 2,9 s. Perlu uji ulang dengan transkrip suara asli |
| Silero VAD + faster-whisper base | 🟡 | Terpasang di venv `~/sabda_venv` (VAD ONNX bawaan, tanpa PyTorch). Uji file 11 s: RTF 0,31–0,34, muat model 1,3 s, teks tepat. Belum: uji bahasa Indonesia & mic USB |
| Prompt NLU → JSON intent (4 ruangan: asisten lab, Pak Kuasairi, Pak Umam, Pak Fuad) | ✅ | `src/sabda_voice/sabda_voice/nlu.py` |
| Node ROS pipeline suara (`sabda_voice`) | 🟡 | VAD → Whisper → kata panggil "Sabda" → NLU → `/voice/command`, `/voice_busy`. Uji audio espeak: 8/8, ±5–7 s per perintah, siap 6 s. Belum: input mic, intent → goal Nav2, kartu suara di web |
| WiFi UTM-LabEksak | ✅ | Ditambahkan di samping hotspot; Tailscale `sabda` tetap |
| Mapping slam_toolbox | ❌ | Butuh LIDAR + odometri |
| AMCL + Nav2, EKF robot_localization | ❌ | Butuh IMU & encoder |
| AprilTag validasi ruangan | ❌ | |

---

## Yang perlu dilakukan di hardware (urutan saran)

1. **Beli BNO055 baru.** Uji dulu langsung di header Pi (VCC pin 1, GND pin 6, SDA pin 3, SCL pin 5) sebelum dipasang ke PCB.
2. **Coba servo** dari tab Servo (V+ 5 V tersambung, mulai dari Tengah 90°).
3. **Ultrasonic:** cek kenapa sensor di konektor US1 terbaca di jalur PC1 (US2).
4. **LIDAR:** sambungkan (5 V dari PCB, data lewat CH340), lalu uji `/scan`.
5. **Masukkan board ke robot** → uji motor bertahap dengan roda diangkat.
6. **Data yang masih dibutuhkan:** diameter roda, jarak antar roda (wheelbase), tegangan & jenis output encoder PG36.
