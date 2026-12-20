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
