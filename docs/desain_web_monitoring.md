# Desain Web Uji & Kalibrasi — Robot SABDA (SB-01)

Status: **DRAF v2 — menunggu jawaban pertanyaan terbuka (bagian 9) sebelum coding.**
Revisi: 2026-12-24 (v2: fokus ke alat uji & kalibrasi developer; v1: 2026-12-21)

---

## 1. Tujuan & ruang lingkup
Web dipakai **developer** (bukan operator/staf) untuk:
1. **Kalibrasi servo pan-tilt kamera**
2. **Uji motor** bertahap (roda diangkat dulu, lalu di lantai)
3. **Uji sensor**: nilai mentah BNO055 dan 5 ultrasonic
4. **Uji speaker**: robot mengeluarkan suara
5. Monitoring pendukung: posisi di peta, scan LIDAR, kamera, perintah suara terakhir, log (`/rosout` + pipeline suara)
6. Kirim robot ke ruangan tujuan (uji navigasi)

Di luar lingkup:
- **Tegangan aki**: tidak dimonitor, karena robot sudah punya LVD (low voltage disconnect) di hardware.
- **Saklar lampu**: relay lampu tidak dikontrol software.
- **Uji mic**: tidak diperlukan.

## 2. Keputusan yang sudah disepakati
| Hal | Keputusan |
|---|---|
| Arsitektur | FastAPI + rclpy (gateway sendiri) + HTML/JS tanpa build step; `foxglove_bridge` hanya untuk debugging |
| Pengguna | Developer, satu login password operator |
| Navigasi otonom saat web putus | **Lanjut** (deadman hanya untuk teleop/uji motor) |
| E-STOP fisik | Sudah ada |
| Kamera | Satu kamera USB, dipakai juga untuk AprilTag; dipasang di pan-tilt servo |
| Ruangan tujuan | 4: Asisten Lab, Pak Kuasairi, Pak Umam, Pak Fuad |
| Kecepatan maks teleop | 0,2 m/s, 0,8 rad/s |
| Log | `/rosout` + log pipeline suara |
| Penyimpanan kalibrasi | **Flash STM32** |
| Link Pi–STM32 | UART TX/RX (STM32 USART1 PA9/PA10) |

---

## 3. Arsitektur
```
 Browser (laptop developer)                 Raspberry Pi 5 (ROS2 Jazzy)
┌────────────────────────┐ HTTP/WS/MJPEG ┌──────────────────────────────────────────┐
│ Tab: Dashboard         │◄─────────────►│ sabda_web (rclpy + FastAPI)  :8080        │
│      Uji Motor         │               │  ├ watchdog deadman per sesi (0,5 s)      │
│      Servo Pan-Tilt    │               │  ├ whitelist perintah, batas kecepatan    │
│      Sensor            │               │  └ cache telemetri → WS (laju tetap)      │
│      Speaker           │               │        │                                  │
│      Navigasi & Log    │               │  twist_mux ─► /cmd_vel ─┐                 │
└────────────────────────┘               │  sabda_audio (speaker)  │                 │
                                         │  stm32_bridge ◄─────────┴── UART ──► STM32│
                                         └──────────────────────────────────────────┘
```
Alasan memilih arsitektur ini (dari perbandingan v1) tetap berlaku: beban CPU terkendali (Pi juga menjalankan Whisper + LLM), API sempit lebih aman, dan deadman bisa diimplementasikan di server.

---

## 4. Halaman & fitur

### 4.1 Dashboard
- Peta, pose robot, dan scan LIDAR (overlay di peta)
- Kamera MJPEG (≤ 10 fps, 640×480)
- Status koneksi STM32 (heartbeat, failsafe aktif/tidak), status E-STOP
- Perintah suara terakhir: transkrip + JSON intent + latensi
- **Kesehatan Raspberry Pi**: suhu CPU (°C) dengan grafik 10 menit terakhir, RPM kipas, status throttling/under-voltage, beban CPU dan RAM. Warna: hijau < 70 °C, kuning 70–80 °C, merah ≥ 80 °C (Pi 5 mulai menurunkan clock di 85 °C). Berguna untuk melihat efek Whisper + LLM saat inferensi suara.

### 4.2 Uji Motor — 3 tahap (roda diangkat), lalu uji lantai
| Tahap | Tujuan | Kontrol di web | Data ditampilkan |
|---|---|---|---|
| 1. PWM | Memastikan motor bisa bergerak | Slider duty per roda (kiri/kanan), −100…+100 %, tombol tahan-untuk-jalan (deadman) | Duty terkirim, arah |
| 2. Encoder | Memastikan data encoder lengkap (tidak ada pulsa hilang, arah benar) | Jalankan PWM tetap N detik; tombol "hitung 1 putaran" | Hitungan tick kiri/kanan, tick/s, arah, grafik |
| 3. Penyamaan kiri–kanan | Menyamakan nilai encoder kanan dan kiri | PWM sama di kedua roda → hitung rasio → faktor koreksi → **simpan ke flash STM32** | Rasio kiri/kanan sebelum & sesudah koreksi |
| 4. Lantai | Uji gerak sebenarnya | Teleop (0,2 m/s, 0,8 rad/s), maju lurus X meter | Odometri vs jarak sebenarnya |

Tahap 1–3 hanya aktif setelah developer mencentang konfirmasi **"roda sudah diangkat"**. Tahap 4 butuh konfirmasi terpisah.

### 4.3 Servo Pan-Tilt
- Slider pan & tilt (derajat atau µs pulsa), tombol "ke tengah"
- Atur dan simpan: **tengah, minimum, maksimum** untuk pan dan tilt → **flash STM32**
- Preview kamera tampil di halaman yang sama agar bisa melihat hasilnya langsung

### 4.4 Sensor (nilai mentah)
- **5 ultrasonic** (depan, depan kanan, depan kiri, samping kanan, samping kiri): jarak (cm), laju update, tanda timeout/out-of-range
- **BNO055**: orientasi (Euler/quaternion), gyro, accel, mag mentah, suhu

### 4.5 Speaker
- Tombol **nada tes** (mis. 1 kHz, 1 detik) dan **sapuan nada** (untuk cek distorsi)
- Putar file suara tes (WAV)
- Kanan/kiri terpisah (jika speaker stereo)
- Pengatur volume (ALSA mixer)
- Status perangkat audio (PCM5102 terdeteksi / tidak)

### 4.6 Navigasi & Log
- Pilih 1 dari 4 ruangan → goal Nav2; tombol batal
- Log: `/rosout` + log pipeline suara, filter level, 200 baris terakhir

---

## 5. Struktur folder (rencana, di `src/`)
```
src/
├── sabda_interfaces/            # ament_cmake: msg/srv khusus
│   ├── msg/VoiceCommand.msg     # stamp, transcript, intent_json, status, latency_ms
│   ├── msg/EncoderTicks.msg     # left, right (int32), stamp
│   ├── msg/ServoState.msg       # pan, tilt
│   ├── srv/MotorPwm.srv         # left_pct, right_pct, duration_ms
│   ├── srv/ServoSet.srv         # pan, tilt
│   ├── srv/CalibSave.srv        # jenis kalibrasi + nilai → simpan ke flash STM32
│   └── srv/PlaySound.srv        # jenis (tone/sweep/file), frekuensi, durasi, kanal
├── sabda_web/                   # ament_python: gateway + frontend
│   ├── sabda_web/{main,ros_gateway,safety,auth,api_http,api_ws,schemas,sysmon}.py
│   ├── web/index.html, css/, js/{app,dashboard,motor,servo,sensor,speaker,nav,log}.js
│   ├── config/web.yaml, config/rooms.yaml
│   ├── launch/web.launch.py
│   └── test/test_safety.py
├── sabda_audio/                 # ament_python: node speaker (nada, file WAV, volume)
├── stm32_bridge/                # node UART ↔ ROS2 (dirancang di tugas protokol UART)
└── sabda_bringup/config/twist_mux.yaml
```

---

## 6. Topic / service / action ROS2

### 6.1 Telemetri (di-subscribe `sabda_web`)
| Nama | Tipe | Sumber |
|---|---|---|
| `/ultrasonic/{front,front_left,front_right,left,right}` | `sensor_msgs/Range` | stm32_bridge |
| `/imu/data_raw`, `/imu/mag` | `sensor_msgs/Imu`, `sensor_msgs/MagneticField` | stm32_bridge |
| `/encoder/ticks` | `sabda_interfaces/EncoderTicks` | stm32_bridge |
| `/servo/state` | `sabda_interfaces/ServoState` | stm32_bridge |
| `/stm32/status` | `diagnostic_msgs/DiagnosticStatus` | stm32_bridge |
| `/map`, TF `map → base_link` | `nav_msgs/OccupancyGrid`, tf2 | map_server, AMCL+EKF |
| `/scan` | `sensor_msgs/LaserScan` | ydlidar_ros2_driver |
| `/camera/image_raw/compressed` | `sensor_msgs/CompressedImage` | node kamera |
| `/voice/command`, `/voice_busy` | `sabda_interfaces/VoiceCommand`, `std_msgs/Bool` | pipeline suara |
| `/rosout` | `rcl_interfaces/Log` | semua node |

Data kesehatan Pi **tidak lewat ROS**: `sabda_web` membacanya langsung tiap 1 detik dari
`/sys/class/thermal/thermal_zone0/temp` (suhu), `/sys/devices/platform/cooling_fan/hwmon/*/fan1_input` (RPM kipas),
`vcgencmd get_throttled` (throttling/under-voltage) dan `/proc/loadavg`, `/proc/meminfo`, lalu mengirimnya ke browser lewat WebSocket.
Modulnya `sabda_web/sysmon.py`. Bacaan sysfs sangat ringan, jadi tidak menambah beban berarti.

### 6.2 Perintah (dipanggil `sabda_web`)
| Nama | Tipe | Keterangan |
|---|---|---|
| `/cmd_vel_web` | `geometry_msgs/Twist` | Teleop uji lantai → twist_mux (timeout 0,5 s) |
| `/motor/pwm` | `sabda_interfaces/srv/MotorPwm` | Uji PWM per roda; STM32 menghentikan otomatis setelah `duration_ms` |
| `/servo/set` | `sabda_interfaces/srv/ServoSet` | Gerak pan-tilt |
| `/calib/save` | `sabda_interfaces/srv/CalibSave` | Simpan faktor encoder / batas servo ke flash STM32 |
| `/audio/play` | `sabda_interfaces/srv/PlaySound` | Uji speaker |
| `/estop`, `/estop_reset` | `std_msgs/Bool` (latched), `std_srvs/Trigger` | E-STOP software (pelengkap tombol fisik) |
| `navigate_to_pose` | action `nav2_msgs/action/NavigateToPose` | 4 ruangan dari `rooms.yaml` |

---

## 7. Failsafe
| Lapis | Di mana | Aturan |
|---|---|---|
| L1 | Browser | Perintah gerak (PWM/teleop) dikirim 20 Hz **hanya selama tombol ditahan**; lepas tombol, blur, atau tab tersembunyi → nol |
| L2 | `sabda_web` | Tidak ada perintah > **0,5 s** atau WebSocket putus → nol. Hanya satu sesi pemegang kendali. Batas kecepatan/duty dipaksa di server |
| L3 | `twist_mux` | Timeout 0,5 s; lock E-STOP & `/voice_busy` |
| L4 | `stm32_bridge` | Perintah basi > 0,3 s → kirim nol; heartbeat ke STM32 |
| L5 | Firmware STM32 | Tidak ada frame valid **200 ms** → motor berhenti. Perintah PWM uji juga punya batas `duration_ms` |
| L6 | Hardware | Tombol E-STOP fisik (sudah ada), LVD aki (sudah ada) |

Navigasi otonom **tidak** memakai deadman web: kalau web putus, robot tetap menyelesaikan goal. Lapis L4–L6 tetap aktif.

---

## 8. Keamanan
- Login password operator → token sesi (cookie HttpOnly)
- API whitelist (hanya 6.2), batas kecepatan & duty di server
- LAN: HTTP. Tailscale: terenkripsi WireGuard
- `foxglove_bridge` hanya untuk debugging, bind ke `127.0.0.1`/IP Tailscale

---

## 9. Pertanyaan terbuka
1. **Servo pan-tilt**: disambung ke PWM STM32 (pin/timer berapa)? Jenis servo (SG90/MG996R/lainnya), rentang pulsa (500–2500 µs?)
2. **Encoder**: berapa PPR encoder dan rasio gearbox (untuk tick/putaran dan RPM)? Encoder quadrature (A/B) di timer encoder STM32?
3. **"Menyamakan encoder kanan dan kiri"**: koreksi berupa **faktor skala PWM** (agar kedua roda sama cepat pada perintah yang sama) atau **faktor skala tick → jarak** per roda (kalibrasi diameter roda)? Usul: keduanya disimpan, yang pertama untuk uji roda diangkat, yang kedua dari uji lantai.
4. **Speaker**: mono atau stereo? Perlu TTS (robot bicara kalimat) di halaman uji, atau cukup nada + file WAV?
5. **Protokol UART**: baudrate berapa (usul 115200)? Firmware STM32 sudah ada sebagian atau mulai dari nol? Format frame dirancang sebagai **tugas tersendiri** sebelum web (usul: biner dengan header, panjang, ID perintah, payload, CRC16).
6. **ROS_DOMAIN_ID**: usul 17.
