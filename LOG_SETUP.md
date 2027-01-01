# LOG_SETUP — Robot SABDA (SB-01)

Catatan semua perubahan sistem. Format: tanggal, apa yang diubah, perintah, verifikasi, cara rollback.

---

## 2026-12-21 — Tugas 1: Pindah sistem ke SSD (Opsi A: boot langsung dari SSD via USB)

### Kondisi awal (hasil cek)
- OS yang berjalan dari SD: **Debian 13 trixie (Raspberry Pi OS Desktop)**, kernel 6.18.60+rpt-rpi-2712 — bukan Ubuntu.
  - SD: `mmcblk0p1` bootfs PARTUUID `39dc211d-01`, `mmcblk0p2` rootfs PARTUUID `39dc211d-02`.
- SSD (`sda`, RX7 NVMe 2242 128GB, adaptor Realtek RTL9210, driver `uas`, 5000M):
  - Sudah berisi **Ubuntu Server 24.04** (kernel 6.8.0-1064-raspi), belum pernah di-boot (writable 3,5 GB).
  - `sda1` system-boot PARTUUID `f4e39ffd-01`, `sda2` writable PARTUUID `f4e39ffd-02`.
  - cloud-init: hostname `asad`, user `asad`, WiFi SSID `asad`, ssh_pwauth aktif.
- EEPROM: bootloader 2026/11/16 (terbaru), `BOOT_ORDER=0xf461` (SD → NVMe → USB → ulang). Tidak diubah.
- Daya: `throttled=0x0`, EXT5V 5,15 V.

### Perubahan (pada SSD saja; SD tidak disentuh)
1. `sda1/cmdline.txt`: `root=LABEL=writable` → `root=PARTUUID=f4e39ffd-02` (backup: `cmdline.txt.bak`)
2. `sda1/config.txt`: tambah `usb_max_current_enable=1` di akhir (section `[all]`) (backup: `config.txt.bak`)
   - Insiden: percobaan pertama salah menulis baris berisi password karena bug pipe `sudo -S`; sudah dipulihkan dari `config.txt.bak` lalu ditambah baris yang benar. Diverifikasi dengan diff + grep: tidak ada sisa password.
3. `sda2/etc/fstab`: `LABEL=writable` → `PARTUUID=f4e39ffd-02`, `LABEL=system-boot` → `PARTUUID=f4e39ffd-01` (backup: `/etc/fstab.bak`)

   - Catu daya saat ini: adaptor resmi Raspberry Pi 27W (5V/5A). Dengan adaptor ini batas USB 1,6 A sudah aktif otomatis lewat USB-PD; `usb_max_current_enable=1` jadi cadangan untuk saat Pi nanti dicatu dari buck converter aki 24V (buck wajib ≥5 A pada 5,1 V).

### Verifikasi sebelum boot
- `e2fsck -n /dev/sda2`: clean. `fsck.vfat -n /dev/sda1`: tanpa error.
- diff file .bak vs baru: hanya baris yang dimaksud berubah.

### Rollback
- Matikan Pi, pasang kembali SD → boot ke Raspberry Pi OS seperti semula (BOOT_ORDER mendahulukan SD).
- Dari SD: mount `sda1`/`sda2`, salin balik `*.bak`, atau flash ulang SSD dengan Raspberry Pi Imager.

### Status
- [x] Poweroff, cabut SD, boot dari SSD
- [x] Verifikasi (2026-12-21, hasil cek setelah boot):
  - OS: Ubuntu 24.04.5 LTS, kernel 6.8.0-1064-raspi
  - `findmnt /` = `/dev/sda2`, `/boot/firmware` = `/dev/sda1`; `/proc/cmdline` berisi `root=PARTUUID=f4e39ffd-02`
  - sda2 ter-expand: 118,7 GB (terpakai 2,3 GB)
  - `usb_max_current_enable=1` aktif; `throttled=0x0`; EXT5V 5,15 V
  - SSD: driver `uas`, 5000M
  - IP baru (DHCP WiFi): **10.252.251.90**; hostname `asad`; user/password sama; zona waktu Asia/Jakarta, jam tersinkron
  - cloud-init: `done` (degraded hanya karena WARNING schema user-data dari Raspberry Pi Imager, tidak ada error)
  - dmesg: `Enable of device-initiated U1/U2 failed` — fitur hemat daya link USB, tidak berpengaruh ke fungsi
- SD card (Raspberry Pi OS) disimpan sebagai cadangan rollback.

---

## 2026-12-21 — apt update && apt upgrade
- Perintah: `sudo DEBIAN_FRONTEND=noninteractive apt-get update` lalu `apt-get -y -o Dpkg::Options::=--force-confdef -o Dpkg::Options::=--force-confold upgrade`
- Hasil: 154 paket di-upgrade, 0 baru, 0 dihapus, exit 0. `dpkg --audit` bersih.
- Ditahan (kept back): `linux-image-raspi` 6.8.0-1064.68 → 6.8.0-1068.72 (butuh `full-upgrade`, menyentuh /boot/firmware → menunggu persetujuan).
- `/var/run/reboot-required` ada (libc6, dbus) → reboot belum dilakukan.
- Password user tidak diubah (sesuai permintaan).
- Kondisi lain: swap 0 B, tidak ada /swapfile; locale C.UTF-8; universe aktif.
- Kipas: pwmfan terdeteksi, trip default 50/60/67,5/75 °C (kipas mati di bawah ~50 °C).

---

## 2026-12-21 — Kipas selalu penuh + upgrade kernel
### A. Kipas (config.txt, disetujui)
- Backup: `/boot/firmware/config.txt.bak-fan`
- Ditambahkan di akhir `/boot/firmware/config.txt`:
  ```
  # SABDA: kipas selalu menyala PENUH sejak boot
  dtparam=fan_temp0=10000,fan_temp0_hyst=2000,fan_temp0_speed=255
  dtparam=fan_temp1=55000,fan_temp1_hyst=3000,fan_temp1_speed=255
  dtparam=fan_temp2=65000,fan_temp2_hyst=3000,fan_temp2_speed=255
  dtparam=fan_temp3=72000,fan_temp3_hyst=3000,fan_temp3_speed=255
  ```
- Rollback: `sudo cp /boot/firmware/config.txt.bak-fan /boot/firmware/config.txt`
### B. Kernel (disetujui)
- Backup kernel lama: `/root/boot-bak/{vmlinuz,initrd.img}` (6.8.0-1064)
- `apt-get full-upgrade`: 1 upgraded, 2 new; flash-kernel memasang 6.8.0-1068-raspi ke /boot/firmware. `dpkg --audit` bersih.
- Rollback: boot dari SD cadangan, salin `/root/boot-bak/*` (di sda2) ke `sda1`.
### Verifikasi setelah reboot
- `uname -r` = 6.8.0-1068-raspi; root = /dev/sda2; tidak ada reboot-required; tidak ada unit gagal
- Kipas: 7475 rpm, pwm=255 pada uptime 0 menit; trip 10/55/65/72 °C
- `throttled=0x0`

---

## 2026-12-21 — Tugas 2: ROS2 Jazzy (deb resmi), tooling, workspace, zram

### 2.1 Perbaikan sumber apt Ubuntu
- Masalah: image Ubuntu dari Raspberry Pi Imager hanya punya suite `noble` + `noble-security` → paket `-dev` bentrok versi (unmet dependencies) saat simulasi instal ROS.
- Perbaikan: `/etc/apt/sources.list.d/ubuntu.sources`: `Suites: noble` → `Suites: noble noble-updates noble-backports` (backup: `/root/ubuntu.sources.bak`).
- `apt full-upgrade` dari noble-updates: 45 paket, tidak perlu reboot.

### 2.2 Repo ROS2 (metode resmi docs.ros.org)
- Paket `ros2-apt-source` 1.3.0~noble dari GitHub ros-infrastructure → `/etc/apt/sources.list.d/ros2.sources` (http://packages.ros.org/ros2/ubuntu noble main).
- Catatan deprecated: metode lama `apt-key` / keyring manual tidak dipakai lagi.

### 2.3 Paket terpasang (`--no-install-recommends`)
| Paket | Versi |
|---|---|
| ros-jazzy-ros-base | 0.11.0-1noble.20261106 |
| ros-dev-tools (colcon, rosdep, vcstool) | 1.0.3 |
| ros-jazzy-demo-nodes-cpp / -py | 0.33.11 |
| ros-jazzy-navigation2 | 1.3.14 |
| ros-jazzy-nav2-bringup | 1.3.14 |
| ros-jazzy-slam-toolbox | 2.8.5 |
| ros-jazzy-robot-localization | 3.8.4 |
| ros-jazzy-foxglove-bridge | 3.6.3 |
- Tahap 1: 1014 paket (499 MB). Tahap 2 `nav2-bringup`: simulasi 304 paket, unduh 141 MB, +743 MB disk (< batas 1,5 GB → diinstal). Ikut terpasang: Gazebo (gz-*-vendor), ros_gz, rviz libs, Qt5/QML, nav2_minimal_tb3/tb4_sim — tidak dijalankan, hanya pustaka.
- RMW: default `rmw_fastrtps_cpp`. `ROS_AUTOMATIC_DISCOVERY_RANGE=SUBNET` (default Jazzy; `ROS_LOCALHOST_ONLY` deprecated). `ROS_DOMAIN_ID` belum diset (default 0).
- Disk: 6,9 GB terpakai dari 117 GB.

### 2.4 rosdep
- `sudo rosdep init` → `/etc/ros/rosdep/sources.list.d/20-default.list`; `rosdep update --rosdistro jazzy` OK.

### 2.5 Workspace `~/sabda_ws`
- `~/sabda_ws` = clone repo GitHub publik `asadbahauddin/sabda-sb01` (HTTPS, read-only di Pi; push dilakukan dari laptop).
- `colcon build` (workspace kosong) OK → `install/`.
- `~/.bashrc` (backup `~/.bashrc.bak-ros`) ditambah blok `# >>> SABDA ROS2 >>>` (salinan: `pi/home/bashrc-sabda.snippet`).

### 2.6 Verifikasi
- `ros2 doctor`: **All 5 checks passed** (ada UserWarning "versi lebih baru" dari indeks rosdistro — info saja, bukan error).
- talker (C++) → listener (Python): 5 pesan "I heard: [Hello World: N]" diterima.
- Shell interaktif baru: `ROS_DISTRO=jazzy`, 37 paket nav2/slam/localization/foxglove terdeteksi.

### 2.7 tmux + zram (tanpa swap file)
- `tmux` 3.4, `systemd-zram-generator`.
- `/etc/systemd/zram-generator.conf`: `zram-size = ram / 2`, `compression-algorithm = zstd`, `swap-priority = 100`.
- Verifikasi: `/dev/zram0` 3,9 GB zstd [SWAP] prio 100, service active; tidak ada `/swapfile`, tidak ada swap di fstab.
- Rollback: `sudo rm /etc/systemd/zram-generator.conf && sudo systemctl daemon-reload && sudo swapoff /dev/zram0`.

### 2.8 YDLIDAR X2 — dicek, BELUM diinstal
- Tidak ada di apt (`apt-cache search ydlidar` kosong) → harus build dari source.
- `YDLIDAR/YDLidar-SDK`: aktif (push 2026-12-16), tag terakhir v1.0.4 → build CMake, install ke `/usr/local`.
- `YDLIDAR/ydlidar_ros2_driver`: branch `master` & `humble`, belum ada branch jazzy. Build di Jazzy gagal tanpa patch — lihat PR #66 (C++17, deklarasi parameter bertipe eksplisit, launch file, QoS) dan issue #72/#54/#47 yang belum di-merge.
- `params/X2.yaml` tersedia (baudrate 115200, lidar_type 1, isSingleChannel true, support_motor_dtr true, frequency 10 Hz, range 0,1–12 m).
- Rencana (menunggu persetujuan): build SDK v1.0.4 → clone driver ke `src/` + terapkan patch PR #66 → udev rule CP2102 (`/dev/ydlidar`) → uji `/scan`.

---

## 2026-12-24 — Pi mati sendiri: penyebab & perbaikan (UART GPIO14/15 dibebaskan)

**Gejala:** Pi kadang mati/reboot sendiri. IP sempat berganti `.90` → `.89` (DHCP hotspot).

**Diagnosis (read-only):**
- Daya aman: `EXT5V_V=5.14 V`, `3V3_SYS=3.33 V`, `throttled=0x0`, suhu 29,6 °C.
- `journalctl --list-boots`: sesi boot berakhir mendadak 03:47, 03:53:53, 03:58:10.
- Log kernel penuh `sysrq: HELP ...` tepat sebelum tiap sesi berakhir (03:46:15, 03:53:24–53, 03:58:10). Waktunya bersamaan dengan flash/reset STM32.
- Penyebab: firmware Pi mengubah `console=serial0,115200` menjadi `console=ttyAMA0,115200` = **GPIO14/15, yang di PCB tersambung ke USART1 STM32**. Data biner/BREAK dari STM32 (230400 baud) masuk ke serial console dan diterjemahkan sebagai Magic SysRq. Di Ubuntu `kernel.sysrq=176` mengizinkan reboot (`b`) dan power-off (`o`).

**Perbaikan (disetujui user):**
1. `/boot/firmware/cmdline.txt`: hapus `console=serial0,115200 ` (backup `cmdline.txt.bak-uart`). Tidak menyentuh `root=PARTUUID=f4e39ffd-02`.
2. `sudo systemctl mask --now serial-getty@ttyAMA0.service` (login serial tidak lagi membalas ke STM32).
3. WiFi power saving dimatikan: `apt install iw` + unit `/etc/systemd/system/wifi-powersave-off.service` (`iw dev wlan0 set power_save off`), enabled.
4. `apt install python3-serial` (pyserial 3.5).
5. Reboot.

**Verifikasi setelah reboot:**
- `/proc/cmdline` hanya `console=tty1`; `/dev/ttyAMA0` grup `dialout` (user `asad` anggota dialout); getty `masked`.
- `iw dev wlan0 get power_save` → `off`; `throttled=0x0`; internet OK (ping 1.1.1.1).
- Uji UART read-only (tanpa kirim perintah) di `/dev/ttyAMA0` 230400: 3 s → 150 frame ENCODER (50 Hz) + 30 frame STATUS (10 Hz), **0 CRC error**, flag FAILSAFE (benar, belum ada perintah).

**Rollback:** `sudo cp /boot/firmware/cmdline.txt.bak-uart /boot/firmware/cmdline.txt`; `sudo systemctl unmask serial-getty@ttyAMA0`; `sudo systemctl disable wifi-powersave-off`.

Catatan: Pi juga dipantau beberapa hari ke depan. Kalau masih mati sendiri tanpa jejak sysrq, cek kabel/adaptor daya (`vcgencmd get_throttled`, `pmic_read_adc EXT5V_V`).

## 2026-12-24 — Firmware STM32 tahap 1 di-flash
- Nucleo-F446RE via ST-LINK (SN …2932), catu U5V. Backup flash lama 512 KB disimpan di laptop (scratchpad).
- `STM32_Programmer_CLI -w build/sabda_stm32.elf -v -rst` → verified. Log USART2: `clock HSE 180000000 Hz`, failsafe aktif.
- Catatan: ST-LINK membaca tegangan target 2,91 V (normal ±3,3 V) — cek pin 3V3 dengan multimeter.

## 2026-12-24 — Tailscale (alamat tetap untuk web & SSH)
- Repo resmi: `/usr/share/keyrings/tailscale-archive-keyring.gpg` + `/etc/apt/sources.list.d/tailscale.list` (`pkgs.tailscale.com/stable/ubuntu noble main`).
- `apt install tailscale` → versi 1.106.6; `tailscaled` active + enabled.
- `tailscale up --hostname=sabda` → login oleh user sendiri lewat link → `Success.`
- Hasil: IP Tailscale **100.65.43.47**, MagicDNS `sabda` (`sabda.<tailnet>.ts.net`). Key expiry 2027-06-21 (disarankan dinonaktifkan di admin console).
- Akses: `ssh asad@sabda`, web nanti `http://sabda:8080`. Perangkat klien (HP/laptop) harus memasang Tailscale dengan akun yang sama.

## 2026-12-24 — ROS_DOMAIN_ID & driver YDLIDAR
- `~/.bashrc` (backup `~/.bashrc.bak-domain`): tambah `export ROS_DOMAIN_ID=17` di blok SABDA. Verifikasi shell baru: `ROS_DOMAIN_ID=17`, `ros2 doctor` 5/5.
- YDLidar-SDK: tag v1.0.4 build OK tapi **tidak cocok** dengan driver PR #66 (tidak ada `setWorkMode`/`setEnableDebug`). Dipakai `master` @ `bb4296c` (SDK 1.2.22), `-DBUILD_TEST=OFF` (test C++11 bentrok gtest C++14), static + PIC, install `/usr/local`.
- `ydlidar_ros2_driver`: clone di `~/sabda_ws/src` (di-.gitignore), branch lokal `sabda-jazzy` = PR #66 @ `b567ce4`. `colcon build` OK → executable `ydlidar_ros2_driver_node` (driver 1.0.2-jazzy).
- udev `/etc/udev/rules.d/99-ydlidar.rules`: CP2102 10c4:ea60 → `/dev/ydlidar` (dialout 0660).
- Paket baru `src/sabda_bringup`: `config/ydlidar_x2.yaml` (port /dev/ydlidar), `launch/lidar.launch.py` (+ TF sementara base_link→laser_frame z=0,20 m).
- Uji tanpa LIDAR: node start, SDK init, error "cannot bind /dev/ydlidar" (wajar, LIDAR belum dicolok). Uji `/scan` menunggu LIDAR terpasang.
- Detail cara pasang ulang: `src/THIRD_PARTY.md`.
- Label LIDAR user: "YDS2MD-1" — tidak ditemukan di sumber publik; model dipastikan saat LIDAR dicolok (log SDK).

## 2026-12-24 — Flash STM32 lewat Pi (OpenOCD) & insiden 3V3 = 5V
- `apt install openocd` (0.12.0, Ubuntu resmi). Nucleo dicolok ke USB Pi lewat extension ber-hub (ST-LINK 0483:374b, `/dev/ttyACM0`).
- **Insiden:** dengan PCB menyala, jalur 3V3 Nucleo (CN7-16) terbaca **5 V** (ST-LINK: target voltage 4,63 V); MCU berhenti merespons SWD dan log. PCB mati → 3V3 normal. Dugaan sumber: modul **PCA9685** (VCC ke 3V3 STM, V+ ke 5V) membocorkan V+ ke VCC. Setelah kabel VCC PCA9685 diputus: target voltage 3,23 V, MCU hidup, firmware jalan. Pengecekan modul (ukur pin VCC saat hanya V+ diberi 5V) masih menunggu user.
  - Desain PCB: VCC PCA9685 dari 3,3 V Pi pin 1 — **jangan disambung** sebelum modul dipastikan tidak bocor (bisa merusak Pi).
- `make flash-pi` diuji: `Programming Finished / Verified OK`, log USART2 lewat `/dev/ttyACM0` di Pi menampilkan boot `clock HSE 180000000 Hz`.
- udev `/etc/udev/rules.d/99-ydlidar.rules` ditambah CH340 1a86:7523 → `/dev/ydlidar` (user memakai USB-TTL CH340 untuk LIDAR).
- Uji LIDAR: driver connect OK, tetapi **0 byte data** (timeout → "Device Failed"). Dugaan: LIDAR tanpa daya (VCC dari rail 5V PCB), TX/RX tertukar, atau pin motor tidak tersambung. Menunggu info wiring.

## 2026-12-24 — Web uji & kalibrasi v0.1 + stm32_bridge
- `apt install python3-fastapi (0.101.0) python3-uvicorn (0.27.1) python3-websockets (10.4)` — repo resmi Ubuntu noble.
- Paket baru di `src/`: `stm32_bridge` (UART `/dev/ttyAMA0` 230400 → `/imu/*`, `/ultrasonic/*`, `/encoder/ticks`, `/stm32/status`; heartbeat 20 Hz) dan `sabda_web` (FastAPI + rclpy, port 8080). Modul protokol dipindah dari `tools/` ke `src/stm32_bridge/stm32_bridge/sabda_proto.py` (tes 12/12 OK).
- Password web: `~/.config/sabda_web/password` (acak, dir 700, file 600, **tidak di repo**).
- Jalankan: `ros2 launch sabda_web web.launch.py` (sementara manual, `nohup setsid`, PID di `/tmp/web.pid`). Akses: `http://sabda:8080` (Tailscale) atau `http://<IP LAN>:8080`.
- Verifikasi: `/` tanpa sesi → 307 ke `/login`; password salah → 401; benar → 200 + cookie HttpOnly SameSite=Strict; `/static/..%2Fpackage.xml` → 404. Dari laptop via Tailscale `http://sabda:8080/login` → 200. WebSocket mengirim kesehatan Pi (32 °C, kipas 7568 rpm, throttled 0x0), status STM32, encoder, ultrasonic. `/encoder/ticks` 50 Hz, `/ultrasonic/*` 9,8 Hz.
- Perbaikan: method `handle` di bridge bentrok dengan `rclpy.Node.handle` (crash) → `on_frame`; rclpy menelan SIGTERM sehingga web tidak bisa dihentikan → `rclpy.init(signal_handler_options=NO)`, uji SIGTERM OK.
- **Masalah terbuka:** STM32 tetap FAILSAFE. Pi TX sudah mengirim 10.010 byte (`/proc/tty/driver/ttyAMA`), STM32 `rx_frames=0`, `crc_errors=0` → jalur **GPIO14 (TX Pi, pin 8) → PA10 (CN10-33)** tidak tersambung / putus. Arah STM32 → Pi normal.
- BNO055: daya modul terputus (info user) → I2C2 scan 0 perangkat.

## 2026-12-24 — Service systemd `sabda-web`
- `/etc/systemd/system/sabda-web.service` (salinan: `pi/etc/systemd/system/sabda-web.service`): user `asad`, `ROS_DOMAIN_ID=17`, `ros2 launch sabda_web web.launch.py`, `KillSignal=SIGINT`, `Restart=on-failure`. `systemctl enable --now`.
- Verifikasi: `is-active`=active, `is-enabled`=enabled, restart → tetap 1 proses bridge, HTTP 200. **Reboot** → service jalan otomatis (uptime 0 menit, UART terbuka, web di 8080), dari laptop `http://sabda:8080/login` → 200.
- Perintah: `sudo systemctl status|restart|stop sabda-web`, log: `journalctl -u sabda-web -f`.
- Catatan: selama service jalan, `/dev/ttyAMA0` dipakai bridge — hentikan service dulu sebelum menguji UART manual.

## 2026-12-25 — Tombol Restart & Matikan Pi di web
- Baru: `/etc/polkit-1/rules.d/50-sabda-power.rules` (root:root 644, salinan `pi/etc/polkit-1/rules.d/`).
  Hanya mengizinkan user `asad` aksi logind reboot/power-off (+ multiple-sessions, ignore-inhibit) tanpa password.
  Rollback: `sudo rm /etc/polkit-1/rules.d/50-sabda-power.rules` (polkitd memuat ulang otomatis).
- sabda_web: `POST /api/system/reboot|shutdown` (wajib login, cek `CanReboot/CanPowerOff` logind = "yes",
  eksekusi `systemctl reboot|poweroff` setelah 1,5 s). Dashboard: tombol + kotak konfirmasi di halaman.
- Shutdown: web publish `/estop` (std_msgs/Bool, transient local) -> stm32_bridge kirim ESTOP 3x.
  Restart: tidak E-STOP (ESTOP firmware terkunci sampai ESTOP_RESET); motor dihentikan failsafe 200 ms.
- Verifikasi: polkitd memuat 7 rule; CanReboot/CanPowerOff = "yes"; tanpa login -> 401;
  restart lewat API -> HTTP 200, web kembali dalam 43 s, `sabda-web` active.
  Shutdown lewat web dan jalur `/estop` -> ESTOP belum diuji sungguhan.

## 2026-12-25 — Perbaikan berhenti-bersih service, tab Uji Motor & Servo
- Masalah: setelah restart service, web tidak menerima /stm32/status selama ~5 menit walau UART normal.
  Dugaan kuat: proses abort saat berhenti ("terminate called", exit -6/-2) meninggalkan shared memory
  Fast DDS yang basi. Perbaikan:
  - sabda_web: rclpy.shutdown() -> join thread spin -> destroy_node (sebelumnya terbalik).
  - stm32_bridge: thread pembaca dihentikan sebelum destroy_node; error per frame tidak mematikan thread.
  - sabda-web.service: `KillMode=mixed` (SIGINT hanya ke ros2 launch, node tidak kena SIGINT dobel),
    `FASTDDS_BUILTIN_TRANSPORTS=UDPv4`, `SupplementaryGroups=... i2c` (untuk PCA9685).
  - Verifikasi: dua kali restart -> kedua node "process has finished cleanly"; data /stm32/status mengalir.
- STM32 sempat reset sendiri (uptime turun ke 240 s), penyebab belum diketahui (dugaan: drop tegangan 5 V
  saat PCA9685/servo disambung).
- Shutdown lewat web diuji: HTTP 200, Pi tidak menjawab ping setelah 25 s.
- Tab Uji Motor: tombol tahan Maju/Mundur/Kiri/Kanan + W/A/S/D, slider PWM per roda, STOP, E-STOP/Reset,
  nolkan encoder. Rantai keamanan: browser kirim tiap 100 ms selama ditahan -> server deadman 0,5 s +
  pengendali tunggal -> stm32_bridge MOTOR_PWM durasi 300 ms, duty maks 30 % (param) -> failsafe 200 ms.
  Topic baru: /motor/pwm (Int32MultiArray [kiri,kanan] per mil), /encoder/reset (Empty), /estop False = reset.
- Tab Servo: PCA9685 0x40 di /dev/i2c-1, CH0 pan, CH1 tilt, 0..180 deg -> 500..2500 us (bisa diatur), tombol
  Tengah & Lepas. Servo dikendalikan langsung oleh sabda_web (belum lewat topic ROS).

## 2026-12-25 — Diagnosis PCA9685 & BNO055 (keduanya tidak terdeteksi)
- PCA9685 di I2C1 Pi: osiloskop menunjukkan SDA/SCL 3,3 V dan ada aktivitas di pin modul (jalur tersambung),
  tetapi tidak ada ACK di semua 128 alamat (termasuk 0x00 general call) -> modul dianggap rusak.
- BNO055: tidak terdeteksi di I2C2 STM32 (SDA/SCL ditukar, pin I2C/PS1 ke GND, power-cycle) dan tidak terdeteksi
  saat dipasang langsung ke I2C1 Pi (kedua orientasi ATX/LRX). Jalur I2C Pi terbukti sehat -> BNO055 kemungkinan rusak.
- Dugaan penyebab bersama: rail 3V3 Nucleo sempat ~4,6–5 V saat V+ PCA9685 bocor ke VCC (lihat entri sebelumnya).
  Penyebab kebocoran belum ditemukan: wajib dicari sebelum memasang modul pengganti.
- Pi sempat melaporkan under-voltage (`throttled=0x50000`).
- Uji lanjutan BNO055 (Pi I2C1): pin I2C ke GND dan ke 3,3 V, kedua orientasi ATX/LRX -> tidak ada ACK.
  Uji UART lewat CH340 (/dev/ttyUSB0, loopback TX-RX lulus): perintah baca CHIP_ID `AA 01 00 01` di 115200
  -> tidak ada jawaban `BB 01 A0` (hanya 1 byte acak sesekali, diduga crosstalk); 57600/38400/9600 kosong.
  Kesimpulan: BNO055 rusak, perlu diganti.

## 2026-12-25 — Ollama + Qwen2.5 1.5B (Q4_K_M)
- Installer resmi `https://ollama.com/install.sh` (461 baris, sha256 17659c24…28a8) dibaca dulu, lalu dijalankan
  sebagai root. Hasil: `ollama` 0.40.25 di /usr/local, user `ollama`, service `ollama.service` (enabled, active),
  API hanya di 127.0.0.1:11434. CPU-only (tanpa GPU), sesuai harapan.
- Model: `ollama pull qwen2.5:1.5b` -> 986 MB, arsitektur qwen2, 1.5B, kuantisasi **Q4_K_M**, konteks 32768.
- Uji NLU (prompt JSON intent + 4 ruangan, `~/dl/uji_llm.py`): **Pi hilang dari jaringan saat uji berjalan**
  dan tidak kembali dalam 4 menit. Dugaan kuat: drop tegangan saat 4 core penuh (sebelumnya sudah tercatat
  under-voltage `0x50000`). Belum terverifikasi; cek `vcgencmd get_throttled` dan `journalctl -b -1` setelah Pi hidup.
- Rollback bila perlu: `sudo systemctl disable --now ollama; sudo rm /usr/local/bin/ollama /etc/systemd/system/ollama.service;
  sudo rm -r /usr/local/lib/ollama /usr/share/ollama; sudo userdel ollama`.

## 2026-12-25 — Penyebab Pi mati saat uji LLM + monitor daya + uji NLU ulang
- Penyebab dipastikan dari journal boot `fa535b92…` (03:49–04:24): kernel `rpi_volt` mencatat
  **"Undervoltage detected!" 72 kali**, mulai 3 s setelah boot; log berhenti mendadak 04:24:35 saat model mulai
  dimuat (tanpa shutdown, tanpa peringatan suhu). Kesimpulan: **under-voltage**, bukan panas.
  File `~/dl/uji_llm.py` ikut terpotong (0 byte) karena mati mendadak.
- Boot berikutnya: 0 under-voltage, EXT5V 5,14 V saat diam.
- Web: Dashboard menampilkan tegangan 5 V masuk (PMIC `EXT5V_V`), tegangan terendah 10 menit, perkiraan daya
  jalur internal (jumlah V×I PMIC, tanpa perangkat USB), dan tanda UNDER-VOLTAGE dari hwmon `rpi_volt`.
- Uji NLU ulang (`tools/uji_nlu_llm.py`, dijaga skrip yang menghentikan model bila tegangan < 4,75 V / alarm):
  muat model 10,6 s; tiap perintah 2,9–4,2 s, ~7 token/s; **benar 5/7** (salah: "kirim map ini ke pak fuad" ->
  berhenti; "cuacanya cerah" -> antar_dokumen). Tegangan terendah 5,10 V, throttled 0x0, suhu 36,7 °C.

## 2026-12-25 — Perbaikan NLU (Qwen2.5 1.5B) v1 -> v2
- `tools/nlu_qwen.py` (v2): prompt sistem + sinonim ruangan + 10 contoh few-shot (/api/chat), keluaran dikunci
  JSON schema enum (`format`), validasi kombinasi, dan verifikasi tujuan berbasis kata kunci (difflib >= 0,75)
  agar robot tidak berangkat ke ruangan yang tidak disebut.
- Set uji `tools/data/nlu_uji.json`: 30 kalimat (variasi kalimat, salah eja ala ASR, orang di luar daftar,
  berhenti/kembali, obrolan). Semua uji dijalankan di Pi dengan penjaga tegangan.
- Hasil: v1 20/30 (67 %), median 3,25 s · v2 awal 29/30 · **v2 final 30/30 (100 %), median 2,92 s, maks 3,79 s**.
  Tegangan terendah 5,07 V, throttled 0x0. CSV per kalimat: `tools/data/hasil/`.
- Catatan: set uji dibuat bersamaan dengan prompt, jadi angka 100 % belum mewakili ucapan nyata. Perlu set uji
  terpisah dari transkrip faster-whisper rekaman suara asli.

## 2026-12-25 — Pipeline suara: faster-whisper + Silero VAD (tanpa mic)
- apt: `python3-venv`, `python3-pip` (--no-install-recommends).
- venv `~/sabda_venv` dengan `--system-site-packages` (rclpy ROS tetap terbaca; dipilih ketimbang conda karena ROS2 Jazzy dibangun untuk Python 3.12 sistem). Ukuran ±194 MB.
- `pip install faster-whisper` → 1.2.1; Silero VAD versi ONNX ikut di dalamnya (tidak perlu PyTorch). Versi dikunci di `tools/requirements-suara.txt`.
- Masalah: PyAV 19.1.0 (terbaru) menghapus argumen `metadata_errors` → `TypeError` di `decode_audio`. Solusi: `pip install "av<17"` → 16.1.0.
- Peringatan pip "fastapi 0.101 butuh starlette<0.28" berasal dari paket apt sistem yang sudah ada sebelumnya; venv tidak memasang starlette/fastapi; web SABDA tetap HTTP 200.
- Model `base` (int8) diunduh otomatis ke `~/.cache/huggingface` (142 MB).
- Alat baru: `tools/jaga_tegangan.py` (pengaman tegangan umum: jalankan perintah apa pun, hentikan bila EXT5V_V < 4,75 V atau alarm under-voltage) dan `tools/uji_whisper.py` (uji berbasis file: VAD, muat model, RTF).
- Uji file contoh `jfk.flac` (11 s, bahasa Inggris, dari repo resmi SYSTRAN/faster-whisper), 4 thread, beam 1, VAD aktif:
  - VAD: 168 ms, 4 bagian ucapan (10,42 s).
  - Muat model: 1,3 s dari cache (114 s saat unduh pertama).
  - Transkripsi: 3,46–3,73 s, **RTF 0,31–0,34**; teks persis sama dengan aslinya.
  - Tegangan terendah 5,080 V, throttled 0x0, suhu 35,6 °C.
- Belum: uji bahasa Indonesia dan uji dari mic USB (ditunda sesuai permintaan).

## 2026-12-25 — WiFi UTM-LabEksak ditambahkan (hotspot tetap ada)
- Penyebab Pi "hilang" saat uji suara: hotspot HP putus (Pi tidak reboot, uptime 8 jam, 0 under-voltage). Pengaman tegangan mencatat terendah 5,080 V selama ±6 jam.
- File baru `/etc/netplan/60-sabda-labeksak.yaml` (600, root): `wlan0.access-points."UTM-LabEksak": {}` (jaringan terbuka). `50-cloud-init.yaml` (hotspot "asad") tidak diubah; netplan menggabungkan keduanya.
- Langkah aman: `netplan generate` → timer pemulihan 5 menit (`systemd-run --unit=sabda-netplan-revert`, hapus file + `netplan apply`) → `netplan apply`.
- Uji paksa ke lab: `wpa_cli select_network 0` + timer `enable_network all` 90 s. Hasil: SSID UTM-LabEksak 5785 MHz, −49 dBm, IP 172.16.8.70/21, gw 172.16.8.1, generate_204 → 204 (tanpa captive portal), Tailscale & web `sabda:8080` HTTP 200. Timer pemulihan lalu dihentikan.
- Kedua jaringan aktif di wpa_supplicant; Pi memakai yang tersedia.
- Catatan keamanan: jaringan terbuka + password lemah → disarankan ufw membatasi SSH/web hanya lewat Tailscale (menunggu persetujuan).

## 2026-12-25 — Node ROS pipeline suara (sabda_voice + sabda_interfaces)
- Paket baru: `sabda_interfaces` (msg `VoiceCommand`: stamp, transcript, intent, tujuan, status, durasi_audio_s, latency_asr_ms, latency_nlu_ms, raw_nlu) dan `sabda_voice` (ament_python).
- Modul: `pemotong.py` (endpointing VAD, hening 0,6 s, min 0,4 s, maks 8 s), `kata_panggil.py` ("Sabda" toleran ejaan, di 3 kata pertama), `asr.py` (faster-whisper base int8, bahasa id, beam 1, prompt awal berisi nama robot & ruangan), `nlu.py` (dipindah dari tools/nlu_qwen.py; tools/ tetap bisa memakai lewat penghubung), `node.py`.
- Topic: `/voice/uji_file` (String, masuk), `/voice_busy` (Bool, latched; true selama ASR+NLU), `/voice/command` (VoiceCommand). Pemicu: selalu dengar + kata panggil (pilihan user).
- Jalankan: `ros2 launch sabda_voice voice.launch.py` (node memakai Python venv lewat `prefix`).
- apt: `espeak-ng`, `python3-pytest`. Uji unit: 11 lulus.
- Perbaikan: pemanasan Whisper (1 s hening + prompt) membuat Whisper mengarang teks sampai batas token → siap 118 s; kini tanpa prompt + `max_new_tokens=4` → ASR siap 3,1 s, NLU siap 3,0 s. Model dimuat `local_files_only` dulu. Node menutup bersih (`ExternalShutdownException` ditangani).
- Uji alur dengan audio espeak-ng (suara sintetis, bukan ukuran akurasi): 8/8 benar (6 perintah ber-kata panggil, 1 diabaikan karena tanpa kata panggil, 1 file berisi 2 kalimat terpotong jadi 2). ASR 2,4–2,7 s (Whisper selalu memproses jendela 30 s sehingga waktunya hampir tetap), NLU 2,5–3,9 s, total 5,1–6,7 s per perintah. Tegangan terendah 5,071 V, throttled 0x0, 33,4 °C. Hasil: `tools/data/hasil/2026-12-25_pipeline_suara_espeak.txt`.

## 2026-12-25 — Prioritas WiFi: asad > UTM-LabEksak
- Netplan 1.1.2 tidak punya kunci prioritas untuk WiFi (dicek di man netplan(5)); prioritas diset di wpa_supplicant.
- `pi/usr/local/sbin/sabda-wifi-prioritas.sh` + `pi/etc/systemd/system/sabda-wifi-prioritas.service` (oneshot, `WantedBy`/`PartOf=netplan-wpa-wlan0.service`, jadi ikut jalan saat boot dan setiap `netplan apply`). Terpasang & enabled.
- Hasil: id0 UTM-LabEksak prioritas 1, id1 asad prioritas 10.
- Pindah sekarang ke asad: `select_network 1`, lalu `enable_network all` setelah 15 s (lab tetap aktif sebagai cadangan). Hasil: SSID asad, 10.252.251.89, internet 204, web via Tailscale 200.
- Batasan: prioritas dipakai saat memilih jaringan (boot/putus); kalau sedang di lab lalu hotspot muncul, Pi tidak pindah otomatis.

## 2026-12-25 — Uji pin BTS7960 lewat SWD (laptop)
- Jalur UART Pi→STM32 putus (STM32: rx_frames 0, crc 0; Pi mengirim normal) dan bus I2C Pi tidak stabil (EAGAIN acak di 0x40/0x41/0x70) → dugaan GND/catu daya PCB. ST-LINK lewat hub USB di Pi gagal enumerasi (error -71); di laptop terdeteksi normal.
- Alat baru `tools/uji_bts_swd.py`: STM32CubeProgrammer CLI, CPU di-halt, PA8/PA11/PB14/PB15/PC8 dijadikan GPIO output lewat baca-ubah-tulis MODER/ODR (BSRR tidak bisa: CLI memverifikasi tulisan, BSRR terbaca 0). Selalu diakhiri semua LOW + reset.
- Dijalankan 3 siklus (motor dilepas): EN HIGH, RPWM HIGH 5 s → LOW 1 s → LPWM HIGH 5 s → LOW 1 s. Level IDR terbaca sesuai di setiap langkah; akhir semua 0, STM32 di-reset.

## 2026-12-25 — Web: kalibrasi roda & gerak terukur
- UART Pi↔STM32 pulih sendiri setelah sambungan diperiksa user (186 frame/8 s, tidak FAILSAFE). Motor sudah bisa digerakkan dari web; kecepatan kiri/kanan berbeda pada PWM sama.
- Modul baru `src/sabda_web/sabda_web/gerak.py` (logika murni) + uji `test/test_gerak.py` (15 lulus, motor simulasi beda kecepatan 36 %): error akhir ±0,4°, selisih kiri-kanan saat jalan 72° → 17° dengan sinkron.
- Konvensi: CW/CCW dilihat dari luar robot; maju = kiri CCW, kanan CW; belok = putar di tempat.
- Kalibrasi disimpan di Pi `~/.config/sabda/kalibrasi.json`: CPR (tick/putaran, diukur dengan garis di roda), tanda motor & encoder per roda (dari "Cek arah": pulsa 15 % 0,6 s + jawaban user maju/mundur).
- Gerak terukur (25 Hz di server web, encoder 50 Hz): naik 0,5 s, melambat 0,25 putaran sebelum target, berhenti per roda, sinkron P (kp 4) pada selisih kemajuan kiri-kanan. Pengaman: duty ≤ motor_max_pm (30 %), batas waktu 10 s + 20 s/putaran, berhenti bila encoder basi > 0,3 s, E-STOP, STOP, atau browser putus.
- Hasil tiap gerak dicatat ke `~/.local/share/sabda/gerak_terukur.csv` (data skripsi).

## 2026-12-25 — PCA9685 pengganti tidak terdeteksi
- Pi I2C-1 (GPIO2/3, mode i2c1 RP1 terverifikasi di pinmux): 3000 transaksi ke 0x40 gagal 100 % (NACK), scan 117 alamat semua NACK. Sempat ada "lost arbitration" & "timeout waiting for bus ready" (jalur tertahan LOW) saat user mengubah sambungan; akhirnya bus bersih (NACK rapi, 0 arbitrasi).
- Uji pembanding: modul disambung ke I2C2 STM32 (PB10/PC12) → boot scan "SCL=1 SDA=1, 0 perangkat". Jadi pin I2C Pi tidak rusak; masalah di modul/sambungannya. Pull-up tambahan tidak perlu (Pi 1,8 kΩ + modul 10 kΩ).
- Dugaan: modul pengganti ikut rusak bila dicolok ke konektor PCB yang dulu bocor 5 V. Langkah berikut (user): uji modul dengan jumper langsung ke header Pi tanpa PCB; ukur VCC/SDA/SCL konektor PCA di PCB tanpa modul.
- UART Pi↔STM32 setelah reset: rx_ok naik, crc_err 0.
- Pi dimatikan (systemctl poweroff).

## 2026-12-25 — PCA9685 terdeteksi di I2C-1 Pi
- Setelah sambungan diperbaiki user: scan I2C-1 menemukan 0x40 (PCA9685) dan 0x70 (alamat All-Call PCA9685, normal).
- MODE1 = 0x11 (nilai default: SLEEP + ALLCALL). Uji 1000x baca register: 1000 sukses, 0 lost arbitration, `throttled=0x0`.
- BNO055 (0x28/0x29) belum terpasang/terdeteksi.

## 2026-12-25 — BNO055 hidup: penyebabnya pin PS0 (S0) mengambang
- Sebelumnya BNO055 tidak menjawab di I2C maupun UART dan sempat dianggap rusak. Pin "I2C" (PS1) sudah ke GND, tetapi PS0 (S0) mengambang.
- Setelah S0 dan S1 sama-sama ke GND (mode I2C biasa) dan modul dinyalakan ulang: scan I2C-1 Pi menemukan **0x29** (BNO055, ADR HIGH), 0x40 dan 0x70 (PCA9685).
- BNO055 reg 0x00..0x03 = `A0 FB 32 0F` (CHIP_ID/ACC/MAG/GYR benar). 100x baca CHIP_ID: 100x 0xA0. 0 lost arbitration.
- PCA9685 bersamaan di bus yang sama: MODE1 0x11, PRE_SCALE 0x1E (default).
- Firmware STM32 (`App/bno055.c`) mendeteksi alamat 0x28/0x29 otomatis, jadi tidak perlu diubah saat BNO055 dipindah ke I2C2.
- Pelajaran: PS0 dan PS1 hanya dibaca saat power-on/reset; keduanya wajib ke GND untuk I2C.

## 2026-12-25 — Pemisahan daya & bus I2C: PCA9685 ke Pi, modul lain ke STM32
- Susunan baru (user): VCC 3,3 V PCA9685 dari Pi (pin 1), SDA/SCL ke I2C-1 Pi. Modul 3,3 V lain (BNO055 dst.) diberi daya 3V3 STM32 dan dibaca lewat I2C2 STM32. Rail 3,3 V Pi dan Nucleo tidak boleh disatukan; hanya GND yang bersama.
- Verifikasi Pi: I2C-1 hanya 0x40 + 0x70 (PCA9685, MODE1 0x11, PRE_SCALE 0x1E), tanpa 0x29 → bus Pi sudah terpisah dari BNO055. 1000x baca PCA9685: 1000 sukses, 0 lost arbitration.
- Rail Pi: 3V3_SYS 3,31–3,36 V, ±90 mA (termasuk beban Pi sendiri), EXT5V 5,14 V, `throttled=0x0`.
- Catatan: hasil scan sempat berganti-ganti selama perakitan (kosong + lost arbitration saat VCC PCA lepas tetapi SDA/SCL tersambung). Uji bocor V+→VCC modul PCA pengganti belum diukur.

## 2026-12-25 — Firmware: I2C2 BNO055 diturunkan ke 100 kHz, timeout 10 ms
- Gejala: BNO055 diberi daya 3V3 Nucleo dan disambung ke I2C2 (ATX/SDA→PC12, LRX/SCL→PB10). Scan boot menemukan 0x29, tetapi driver gagal menulis konfigurasi (err naik 5→10, `imu_ok=false`). Register I2C2/GPIO via SWD normal (AF open-drain, jalur idle HIGH, tanpa flag error).
- Dugaan: 400 kHz + timeout 3 ms terlalu ketat untuk kabel jumper/pull-up modul (BNO055 memakai clock stretching). Di Pi (100 kHz) BNO055 lancar.
- Perubahan `firmware/sabda_stm32/App/bno055.c`: `ClockSpeed` 400000 → 100000, `I2C_TIMEOUT_MS` 3 → 10. Build OK (text 22336 B), flash lewat ST-LINK di laptop (CubeProgrammer, verified).
- Hasil: log boot `IMU@0x29 head=15.1 roll=0 pitch=0 ... acc≈(2,-7,955) cm/s² calib S0 G3 A3 M3 T=24C err=0`; `/stm32/status` imu_ok=true.

## 2026-12-25 — Speaker: PCM5102 (I2S) aktif + volume perangkat lunak
- Disetujui user. `sudo cp /boot/firmware/config.txt /boot/firmware/config.txt.bak-audio`, lalu baris `dtoverlay=hifiberry-dac` ditambahkan di akhir `config.txt` (blok `[all]`). `apt install alsa-utils`. Reboot.
- Hasil: kartu `card 0: sndrpihifiberry ... pcm5102a-hifi-0`. `throttled=0x0`.
- `/etc/asound.conf` (salinan di `pi/etc/asound.conf`): default → plug → softvol "Master" (min -51 dB, max 0 dB, belum dikalibrasi) → plughw:sndrpihifiberry. PCM5102 tidak punya mixer hardware.
- Volume awal Master 30% (-35,8 dB) sesuai permintaan user. Uji nada 440 Hz kiri lalu kanan (`speaker-test -s 1/-s 2`) berjalan tanpa error.
- Berikutnya: kalibrasi batas volume maksimal speaker kecil (turunkan `max_dB` sesuai titik suara mulai pecah).

## 2026-12-25 — Web: tab Speaker
- Modul baru `src/sabda_web/sabda_web/audio.py` (sinus PCM 48 kHz -6 dBFS dengan fade, `espeak-ng -v id` → `aplay -D default`, volume lewat `amixer sset Master`, satu suara sekaligus, STOP membunuh proses). Batas volume `cap_pct` (awal 30%) di `~/.config/sabda/audio.json`; web menolak volume di atas batas kecuali langkah kalibrasi (Naik/Turun 5% + kalimat uji, "Tandai: mulai pecah" → batas = volume − 5%, "Simpan batas = volume ini", reset ke 30%).
- `main.py`: perintah WebSocket `spk_volume`, `spk_sine`, `spk_say`, `spk_kal`, `spk_stop`; status `speaker` ikut dipush.
- Layanan `sabda-web`: `SupplementaryGroups` ditambah `audio` (`pi/etc/systemd/system/sabda-web.service`, dipasang ke `/etc/systemd/system/`, `daemon-reload`, restart).
- Uji di Pi: 21 unit test lulus (6 speaker + 15 gerak). Lewat WebSocket: minta 80% → dibatasi 30%; sinus 2 s berjalan lalu selesai sendiri; ucapkan teks berjalan; STOP menghentikan sinus 10 s; tanpa error.
- Belum: bunyi dari speaker belum dikonfirmasi user (cek pad XSMT PCM5102, daya XH-A232). Setelah kalibrasi, `max_dB` di `/etc/asound.conf` diturunkan sesuai batas (perlu persetujuan).

## 2026-12-26 — Daya Pi dari stepdown & YDLIDAR X2 jalan
- Pi kini diberi daya dari stepdown aki → 5 V 8 A. Awalnya EXT5V 4,82–4,89 V, undervoltage berulang (`throttled=0x50005`) dan adaptor CH340 gagal enumerasi (`error -71`). Setelah stepdown dinaikkan: EXT5V 5,13–5,19 V, hanya 1 catatan undervoltage saat boot.
- Wiring LIDAR: VCC 5 V dari PCB, GND bersama (PCB + adaptor), TX LIDAR → RXD CH340, M_CTR tidak disambung; pin 5V adaptor tidak dipakai.
- Data mentah 115200: 20 668 byte/3 s, 267 header paket `AA55`.
- `ros2 launch sabda_bringup lidar.launch.py`: health good, Scan Frequency 10 Hz (konfig), Sample Rate 3 K; error "Fail to get baseplate device information" wajar (X2 tanpa jalur RX). `/scan` terukur **8,1 Hz**, 370 titik/scan (287 valid), jarak 0,87–11,84 m, sudut −180..180°, resolusi 0,98°.
- Batas volume speaker sementara dinaikkan 30 → 100 % (`~/.config/sabda/audio.json`) untuk kalibrasi oleh user.

## 2026-12-26 — Monitor aki, arah tombol motor, batas speaker, QR ruangan
- Monitor aki (commit 15208e2): firmware membaca PA4 (ADC1_IN4, koreksi VREFINT) → frame `0x85 BATTERY` 5 Hz; `stm32_bridge` → `/battery` (`batt_ratio` 12,1); web: kartu "Aki 24 V" + banner, shutdown otomatis bila rata-rata 10 s < 23,5 V selama 30 s. Bridge & web terpasang di Pi; **firmware belum di-flash** (ST-LINK tidak tersambung), jadi `/battery` belum berisi data.
- Tombol arah uji motor kini memakai `tanda_motor` hasil "Cek arah" (sebelumnya PWM mentah → Maju malah belok kiri karena motor kiri terpasang terbalik, `tanda_motor.l = -1`).
- Batas volume speaker hasil kalibrasi user: **75 %** (`cap_dikalibrasi=true`).
- QR ruangan: `tools/buat_qr_ruangan.py` → `docs/qr_ruangan/` (isi `SABDA:<id>`; ruang_asisten, ruang_pak_umam, ruang_pak_kusairi, ruang_pak_fuad; lembar A4 2x2, QR 80 mm, koreksi galat H).
- Tegangan Pi setelah 39 menit: EXT5V ~5,2 V, `throttled=0x0`, 0 catatan undervoltage.
- Firmware monitor aki di-flash lewat Pi (OpenOCD, ST-LINK di USB hub): `Verified OK`. Log VCP: `BATT PA4=2140 mV VDDA=3304 mV`. `/battery` 5 Hz: 25,87–25,91 V (ratio 12,1) — menunggu kalibrasi dengan multimeter.
- USB hub (Huasheng 214b:7260, 2 tingkat) di Pi: mic USB **Jieli 4c4a:4155** terdeteksi sebagai `card 3: USB Composite Device` (snd-usb-audio), ST-LINK `/dev/ttyACM0`.

## 2026-12-27 — Urutan ultrasonik, kalibrasi aki 2 titik, LIDAR & kamera di web
- Urutan nama ultrasonik dicocokkan dengan posisi fisik (user): US1..US5 = samping kanan, depan, depan kanan, depan kiri, samping kiri (`web.launch.py`). US1 yang selalu 0 ternyata **samping kanan**, bukan depan.
- Kalibrasi aki 2 titik (multimeter vs PA4): 25,1 V @ 2,140 V dan 24,0 V @ 2,075 V → `batt_ratio 16.92`, `batt_offset_v -11.12`. Terverifikasi: web 23,99 V saat multimeter 24,0 V.
- LIDAR kini ikut jalan bersama service `sabda-web` (include `lidar.launch.py`); `/scan` 8,2 Hz, 289/370 titik valid. Tab Sensor: tampilan scan dari atas (zoom 1–12 m, opsi putar 180°, rintangan terdekat).
- Kamera Logitech C270 (046d:0825, `/dev/video0`): MJPEG `/api/camera.mjpg` (wajib login, 401 tanpa sesi), 640×480 ±10 fps, kamera hanya dibuka saat ada penonton dan ditutup 3 s setelahnya. Kartu Kamera di tab Servo. Uji curl: frame 640×480 terbaca. Memakai `python3-opencv` 4.6.0 (sudah terpasang, repo Ubuntu).
- Kamera: orientasi gambar default dibalik vertikal (kamera terpasang terbalik), pilihan balik V/H di web disimpan di `~/.config/sabda/kamera.json`.
- LIDAR terpasang dengan 0° menghadap kiri robot (benda di depan tampil di kanan). Koreksi: TF `base_link→laser_frame` yaw +90° (`lidar.launch.py` argumen `yaw`, diisi `LIDAR_YAW` dari `web.launch.py`) dan tampilan web memakai sudut yang sama. Terverifikasi `tf2_echo`: RPY [0, 0, 90°]. Opsi "Putar 180°" dihapus.
- BNO055 kembali tidak terdeteksi (`err=0`, tak ada ACK di 0x28/0x29) setelah kabel dipindah; menunggu pengecekan PS0/PS1, VIN, SDA/SCL oleh user.
- Koreksi lanjutan LIDAR: setelah yaw +90° kiri-kanan masih terbalik (data X2 tercermin). Perbaikan: `inverted: true` di `ydlidar_x2.yaml` dan yaw TF −90°. Verifikasi: profil scan baru cocok dengan profil lama yang dicerminkan (selisih rata-rata 0,175 m vs 2,19 m tanpa cermin); `tf2_echo` RPY [0, 0, −90°].

## 2026-12-28 — Keputusan AprilTag, evaluasi NLU, kamera (DITUNDA)
- Dicatat di CLAUDE.md bagian "KEPUTUSAN": AprilTag 36h11 (ID 0 Home, 1 Ruang Asisten, 2 Pak Umam, 3 Pak Kusairi, 4 Pak Fuad); ejaan final "Kusairi" (`pak_kusairi`, kata kunci kusairi/kuasairi/kusari/pak kus); evaluasi B-1 + B-2 dengan aturan pemetaan `general_command` disetujui dulu; folder `eval/` di repo, dataset uji di-gitignore; kamera lewat node `v4l2_camera` (MJPG); daftar ruangan NLU dari `ruangan.yaml`; `apriltag_ros` (christianrauch); kalibrasi kamera tanpa GUI (OpenCV `calibrateCamera` → YAML camera_info).
- Belum ada perubahan sistem untuk poin-poin ini (ditunda).

## 2026-12-28 — Aki saat hidup, tab Jaringan (WiFi), IP cadangan Ethernet
- **Aki saat hidup** (`sabda_web/aki_sesi.py`): tegangan awal = rata-rata 10 s pertama saat motor diam, per boot (boot_id; restart layanan web tidak membuat sesi baru). Kartu Aki: saat hidup / sekarang / turun / lama hidup + riwayat 5 sesi. File `~/.local/share/sabda/aki_sesi.csv` (disimpan tiap 60 s). Sesi tanpa shutdown normal ditandai `putus` (biasanya LVD). Sesi pertama (boot 04:48) baru tercatat saat layanan web di-restart pada uptime 54 menit, jadi v_awal sesi ini 25,65 V bukan tegangan tepat saat hidup; sesi berikutnya benar. Tes: 5 lulus.
- **Tab Jaringan** (`sabda_web/jaringan.py`): sinyal WiFi aktif (dBm, label, bar), pita & kecepatan link, IP, ping router + paket hilang 1 menit, Ethernet, Tailscale; dibaca tiap 5 s tanpa memindai (`iw dev wlan0 link` + 1 ping). Scan hanya lewat tombol. Terverifikasi: UTM-LabEksak −57 dBm "sangat baik", 5 GHz, 260 Mbit/s, ping router 2,6 ms. Tes: 3 lulus.
- **Pembantu WiFi** `/usr/local/sbin/sabda-wifi` (root:root 755, dari `src/sabda_web/system/sabda-wifi`) + `/etc/sudoers.d/sabda-wifi` (440, `visudo -c` OK): user `asad` hanya boleh menjalankan pembantu itu tanpa password (terverifikasi `sudo -n /bin/true` tetap ditolak). Perintah: scan, list, add (password lewat stdin), delete (hanya jaringan dari web, bukan yang aktif), connect (pengaman: 45 s, wajib internet opsional, kembali otomatis ke jaringan semula). Jaringan dari web disimpan di `/etc/netplan/70-sabda-wifi.yaml` (600). Mengubah jaringan di web wajib password web. Validasi masukan terverifikasi (password pendek, SSID dengan kutip, hapus jaringan aktif/bawaan, sambung ke jaringan tak tersimpan: semua ditolak tanpa perubahan). Scan: hanya 2 AP terlihat (UTM-LabEksak 2,4 & 5 GHz).
- **IP cadangan Ethernet**: `/etc/netplan/70-sabda-eth.yaml` (600) `eth0: addresses: [192.168.50.2/24]` di samping DHCP. `netplan generate` OK, `netplan apply` lewat `systemd-run` (agar tak terhenti bila SSH putus). `10-netplan-eth0.network` berisi `DHCP=yes` + `Address=192.168.50.2/24`; WiFi tetap tersambung. Alamat aktif saat kabel dicolok (sekarang no-carrier) — belum diuji dengan kabel. Laptop: IP manual 192.168.50.1/24. Subnet lab 172.16.8.0/21, tidak bentrok. Salinan konfigurasi di `pi/etc/`.
- Servo pan-tilt: pemetaan kanal ditukar sesuai pemasangan fisik — CH0 = tilt (pitch), CH1 = pan (yaw) (`servo.py` `CHANNELS`, label tab Servo). Pulsa min/max berlaku untuk kedua servo, jadi tidak ada kalibrasi per servo yang perlu dipindah.
- Arah servo (diamati user): pan/yaw 0° = kiri, 180° = kanan; tilt/pitch 0° = atas, 180° = bawah; 90° = lurus. Keterangan ditambahkan di bawah slider tab Servo. Catatan untuk TF kamera nanti (REP-103): yaw = −(pan − 90°), pitch = +(tilt − 90°).

## 2026-12-29 — STM32 (Nucleo F446RE) rusak: chip hubung singkat internal
- Gejala: chip STM32 panas. ST-LINK (dari laptop, STM32_Programmer_CLI mode HOTPLUG) membaca tegangan target hanya 0,12–1,46 V (normal 3,3 V) dan "No STM32 target found", juga setelah semua kabel luar dicabut (hanya USB).
- Uji isolasi: jumper JP6 (IDD) dilepas → rail 3V3 kembali normal ±3,3 V. Kesimpulan: chip STM32F446 hubung singkat di dalam (rusak); regulator dan board lain masih sehat.
- Dugaan penyebab (belum terbukti): tegangan 5 V masuk ke pin STM32 — sebelumnya PC1 (TRIG US2) terukur 4,7 V — dan/atau modul (ultrasonik dari buck 5 V) sudah bertegangan saat STM32 belum bertegangan, sehingga arus masuk lewat dioda pelindung pin (latch-up).
- Sebelum memasang Nucleo pengganti: dengan Nucleo dicabut dan sistem menyala, ukur setiap ujung kabel yang masuk ke Nucleo terhadap GND; semua sinyal harus ≤ 3,3 V (TRIG seharusnya 0 V karena output dari STM). Perbaiki sumber 5 V yang ditemukan dulu.
- Firmware ada di repo (firmware/sabda_stm32), kalibrasi di Pi (~/.config/sabda/kalibrasi.json); Nucleo baru cukup di-flash ulang.
