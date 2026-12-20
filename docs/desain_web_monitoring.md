# Desain Web Monitoring & Kontrol — Robot SABDA (SB-01)

Status: **DRAF — menunggu jawaban pertanyaan terbuka (bagian 6) sebelum coding.**
Tanggal: 2026-12-21

---

## 1. Kebutuhan

| Kategori | Item |
|---|---|
| Monitoring | Tegangan aki, 5 ultrasonic, posisi robot di peta, scan LIDAR, kamera, perintah suara terakhir (transkrip + JSON intent), log |
| Kontrol | Teleop (maju/mundur/belok), EMERGENCY STOP, pilih ruangan tujuan, saklar lampu |
| Akses | LAN, nanti via Tailscale |
| Keselamatan | Berhenti otomatis jika koneksi web putus / tidak ada perintah > 0,5 s (deadman). STM32 punya failsafe 200 ms |

Batasan penting: Pi 5 juga menjalankan Nav2 + AMCL + EKF + faster-whisper + Qwen2.5 1.5B. **Beban web harus sekecil mungkin**, terutama saat inferensi suara.

---

## 2. Perbandingan arsitektur

> Angka CPU/RAM adalah **perkiraan awal** (berdasarkan cara kerja masing-masing: C++ passthrough vs serialisasi JSON di Python). Akan **diukur** di Pi (`top`/`pidstat`) sebelum keputusan final dicatat di skripsi.

| Kriteria | A. Foxglove + `foxglove_bridge` | B. `rosbridge_suite` + web custom (roslibjs) | C. FastAPI + rclpy (gateway sendiri) + web custom |
|---|---|---|---|
| Cara kerja | Bridge C++ meneruskan pesan CDR mentah via WebSocket; UI = aplikasi Foxglove | Bridge Python mengubah setiap pesan ROS ↔ JSON; browser bicara "bahasa ROS" | Node rclpy berlangganan topic yang perlu saja, meringkas data, menyajikan REST + WebSocket + MJPEG |
| CPU Pi (perkiraan) | Rendah (~3–8 % 1 core); tak ada konversi | Tinggi untuk scan/peta/kamera (JSON + base64), bisa 30–60 % 1 core | Sedang & terkendali (~10–20 % 1 core); scan di-decimate, peta dikirim sekali sebagai PNG, kamera MJPEG passthrough |
| RAM (perkiraan) | ~30–60 MB | ~80–150 MB | ~70–120 MB |
| Bandwidth | Besar (data mentah, semua topic yang di-subscribe klien) | Paling besar (JSON) | Kecil (hanya yang ditampilkan, sudah diringkas) |
| Kemudahan | Paling cepat: tanpa coding UI; panel peta/scan/kamera/plot/teleop siap | Sedang: banyak tutorial, tapi UI tetap dibuat sendiri | Paling banyak kode (backend + frontend), tapi semuanya milik sendiri |
| UI untuk pengguna awam (staf) | Kurang cocok: UI developer, perlu akun Foxglove, tombol E-STOP & pilih ruangan harus lewat panel Publish/extension | Bisa dibuat ramah | Bisa dibuat ramah, mobile-friendly |
| Deadman / failsafe | Tidak ada bawaan untuk putus koneksi | Tidak ada bawaan; harus di node lain | **Native**: watchdog per sesi di server, tahu persis kapan WebSocket putus |
| Keamanan | Lemah: siapa pun di jaringan bisa publish ke topic apa pun (tanpa auth) | Lemah: seluruh graph ROS terbuka (bisa publish `/cmd_vel` langsung); `rosauth` tidak terawat | **Kuat**: API sempit (whitelist perintah), login + token, batas kecepatan, satu pemegang kendali |
| Nilai untuk skripsi | Rendah (pakai alat jadi) | Sedang | Tinggi (desain failsafe & arsitektur bisa ditulis/diuji) |

### Rekomendasi: **C (FastAPI + rclpy) untuk UI operator**, + `foxglove_bridge` **khusus debugging developer**
- Operator/staf memakai web SABDA (C): ringan, aman, failsafe jelas.
- Developer memakai Foxglove (A) hanya saat debugging. Bridge di-bind ke `127.0.0.1`/IP Tailscale saja dan **tidak** dijalankan saat operasi normal — tidak menambah beban dan tidak membuka celah.
- B tidak dipilih: beban CPU terbesar justru pada data yang paling sering dikirim (scan, kamera), dan keamanannya paling lemah.

---

## 3. Arsitektur yang direkomendasikan

```
 Browser (HP/laptop)                         Raspberry Pi 5 (ROS2 Jazzy)
┌──────────────────────┐  HTTP/WS/MJPEG  ┌────────────────────────────────────────┐
│ index.html + JS      │◄───────────────►│ sabda_web (rclpy + FastAPI/uvicorn)    │
│ - peta+pose+scan     │   :8080         │  ├ cache data (pose, scan, aki, US...) │
│ - kamera (MJPEG)     │                 │  ├ watchdog deadman per sesi           │
│ - teleop / E-STOP    │                 │  └ whitelist perintah                  │
│ - pilih ruangan/lampu│                 │        │ /cmd_vel_web  /estop          │
└──────────────────────┘                 │        ▼                               │
                                         │ twist_mux ──► /cmd_vel ──► stm32_bridge│──UART──► STM32
                                         │   ▲  ▲ lock: /estop, /voice_busy       │  (failsafe 200 ms)
                                         │   │  └─ /cmd_vel_nav (Nav2)            │
                                         └────────────────────────────────────────┘
```

- Satu proses `sabda_web`: node rclpy di-spin di thread terpisah (`MultiThreadedExecutor`), FastAPI/uvicorn di thread utama. Data ROS disimpan di cache; WebSocket mengirim snapshot dengan laju tetap (bukan meneruskan setiap pesan).
- `twist_mux` (paket resmi `ros-jazzy-twist-mux`) memilih sumber kecepatan berdasarkan prioritas + timeout, dan punya **lock** untuk E-STOP dan "robot sedang inferensi suara".

### 3.1 Laju data ke browser
| Data | Laju | Pengolahan di server |
|---|---|---|
| Pose robot | 10 Hz | TF `map → base_link` |
| Scan LIDAR | 5 Hz | Decimate ke ≤ 360 titik, transform ke frame `map`, kirim array float16/kompak |
| Peta | Sekali + saat berubah | `OccupancyGrid` → PNG (di-cache) |
| Aki, ultrasonic, status | 2–5 Hz | Ringkas jadi satu JSON |
| Kamera | ≤ 10 fps, 640×480 | MJPEG dari `CompressedImage` (tanpa decode/encode ulang) |
| Suara & log | Event | Push saat ada pesan baru; log di-buffer 200 baris terakhir |

---

## 4. Struktur folder (rencana, di `src/`)

```
src/
├── sabda_interfaces/            # ament_cmake: msg/srv khusus
│   ├── msg/VoiceCommand.msg     # stamp, transcript, intent_json, status, latency_ms
│   ├── msg/UltrasonicArray.msg  # (opsional) 5 Range dalam satu pesan
│   └── srv/GoToRoom.srv         # string room_id → bool accepted, string message
├── sabda_web/                   # ament_python
│   ├── package.xml / setup.py / setup.cfg
│   ├── sabda_web/
│   │   ├── main.py              # entry point: rclpy + uvicorn
│   │   ├── ros_gateway.py       # subscriber/publisher/action client + cache
│   │   ├── safety.py            # watchdog deadman, control lock, rate limit
│   │   ├── auth.py              # login, token sesi
│   │   ├── api_http.py          # REST: /api/rooms, /api/lamp, /api/estop, /stream.mjpg, /map.png
│   │   ├── api_ws.py            # WebSocket: telemetri keluar, teleop masuk
│   │   └── schemas.py           # pydantic: format pesan WS/REST
│   ├── web/                     # frontend statis (tanpa build step)
│   │   ├── index.html
│   │   ├── css/style.css
│   │   └── js/{app,map,teleop,camera,voice,log}.js
│   ├── config/web.yaml          # port, batas kecepatan, timeout, laju kirim
│   ├── config/rooms.yaml        # id ruangan → pose (x, y, yaw) di frame map
│   ├── launch/web.launch.py
│   └── test/test_safety.py      # uji watchdog & lock (pytest)
└── sabda_bringup/
    └── config/twist_mux.yaml    # prioritas, timeout, lock
```

---

## 5. Topic / service / action ROS2

### 5.1 Monitoring (di-subscribe `sabda_web`)
| Nama | Tipe | Sumber |
|---|---|---|
| `/battery_state` | `sensor_msgs/BatteryState` | stm32_bridge |
| `/ultrasonic/front`, `/front_left`, `/front_right`, `/left`, `/right` | `sensor_msgs/Range` | stm32_bridge |
| `/map` | `nav_msgs/OccupancyGrid` (QoS transient_local) | map_server |
| TF `map → base_link` | tf2 | AMCL + EKF |
| `/scan` | `sensor_msgs/LaserScan` (QoS best_effort) | ydlidar_ros2_driver |
| `/camera/image_raw/compressed` | `sensor_msgs/CompressedImage` | node kamera |
| `/voice/command` | `sabda_interfaces/VoiceCommand` | pipeline suara |
| `/voice_busy` | `std_msgs/Bool` | pipeline suara |
| `/rosout` | `rcl_interfaces/Log` | semua node |
| `/navigate_to_pose/_action/feedback` & status | `nav2_msgs/action/NavigateToPose` | Nav2 |
| `/stm32/status` | `diagnostic_msgs/DiagnosticStatus` | stm32_bridge (link UART, failsafe aktif, error) |

### 5.2 Kontrol (dipublish / dipanggil `sabda_web`)
| Nama | Tipe | Keterangan |
|---|---|---|
| `/cmd_vel_web` | `geometry_msgs/Twist` | Input teleop ke twist_mux (prioritas tinggi, timeout 0,5 s) |
| `/estop` | `std_msgs/Bool` (QoS reliable + transient_local) | Latched; lock prioritas tertinggi di twist_mux; stm32_bridge kirim frame STOP |
| `/estop_reset` | `std_srvs/Trigger` | Reset E-STOP hanya lewat aksi eksplisit |
| `navigate_to_pose` | action `nav2_msgs/action/NavigateToPose` | Ruangan → pose dari `rooms.yaml`; bisa di-cancel |
| `/lamp/set` | `std_srvs/SetBool` | Saklar lampu (lewat stm32_bridge / GPIO) |

### 5.3 twist_mux (rencana)
| Input | Topic | Prioritas | Timeout |
|---|---|---|---|
| Web teleop | `/cmd_vel_web` | 100 | 0,5 s |
| Nav2 | `/cmd_vel_nav` | 10 | 0,5 s |

| Lock | Topic | Prioritas | Efek |
|---|---|---|---|
| E-STOP | `/estop` | 255 | Semua input diblokir |
| Inferensi suara | `/voice_busy` | 200 | Robot berhenti selama inferensi |

> Catatan Jazzy: Nav2 Jazzy masih default `Twist` (bukan `TwistStamped`); dicek ulang saat implementasi.

---

## 6. Desain failsafe (berlapis)

| Lapis | Di mana | Aturan |
|---|---|---|
| L1 | Browser | Teleop dikirim 20 Hz **hanya selama tombol/joystick ditekan**; lepas tombol, `pointerup`, `blur`, tab tersembunyi → kirim nol dan berhenti mengirim |
| L2 | `sabda_web` | Watchdog per sesi: tidak ada pesan teleop > **0,5 s** → publish nol sekali lalu berhenti publish. WebSocket tertutup → nol seketika. Hanya **satu sesi pemegang kendali**, sisanya view-only. Kecepatan dibatasi server (bukan dipercaya dari browser) |
| L3 | `twist_mux` | Timeout input 0,5 s; lock E-STOP & voice_busy |
| L4 | `stm32_bridge` | `/cmd_vel` basi > 0,3 s → kirim nol; heartbeat ke STM32 20 Hz |
| L5 | Firmware STM32 | Tidak ada frame valid **200 ms** → PWM 0 / rem |
| L6 | Hardware | **Tombol E-STOP fisik** yang memutus daya motor (disarankan; software bukan perangkat safety-rated) |

E-STOP dari web: dikirim lewat dua jalur sekaligus — `/estop` (latched) **dan** cancel semua goal Nav2. Hanya bisa dilepas dengan `/estop_reset` + konfirmasi di UI. Tombol E-STOP selalu tampil, tidak butuh hak kendali (semua sesi boleh menekan).

---

## 7. Keamanan
- Login (password operator) → token sesi; role **operator** (kendali) dan **viewer** (lihat saja).
- API whitelist: hanya perintah di 5.2; tidak ada publish topic bebas.
- Batas kecepatan & rate limit di server.
- LAN: HTTP biasa. Tailscale: lalu lintas terenkripsi WireGuard; opsional HTTPS via `tailscale serve`.
- `foxglove_bridge` hanya untuk debugging, bind ke `127.0.0.1`/IP Tailscale, tidak autostart.

---

## 8. Pertanyaan terbuka (perlu dijawab sebelum coding)
Lihat daftar di percakapan / issue — akan disalin ke sini setelah dijawab.
