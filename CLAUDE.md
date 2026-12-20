# CLAUDE.md — Konteks Proyek

## PROYEK
Robot SABDA (SB-01), robot pengantar dokumen indoor untuk skripsi
"Implementasi Speech Recognition dan NLU Berbasis LLM pada Robot Pengantar Dokumen untuk Navigasi Otonom Indoor".
Mahasiswa: Asad, Teknik Mekatronika, Universitas Trunodjoyo Madura.

## HARDWARE
- Raspberry Pi 5 8GB, Ubuntu Server 24.04 (headless, akses via SSH)
- Penyimpanan: SD card (boot) + SSD NVMe via adaptor USB di port USB 3.0 biru. HAT SSD PCIe rusak, tidak dipakai.
- STM32 Nucleo F446RE (firmware real-time, dikerjakan di laptop pakai STM32CubeIDE)
- Link RPi<->STM32: UART (STM32 USART1 PA9/PA10)
- Sensor: YDLIDAR X2 (via CP2102 ke USB RPi), 5x HC-SR04 (depan, depan kanan, depan kiri, samping kanan, samping kiri), BNO055 (I2C2 di STM32), encoder 2 roda
- Aktuator: 2 motor DC 24V + BTS7960, kinematika DDMR
- Daya: 2x aki VRLA 12V 12Ah seri (24V), batas aman BTS7960 27,5V; robot wajib OFF saat charge
- Audio: mic USB conference, speaker via PCM5102 + XH-A232; kamera USB

## SOFTWARE (target)
- ROS2 Jazzy, slam_toolbox (mapping sekali), AMCL + Nav2 (navigasi), robot_localization EKF, AprilTag untuk validasi ruangan & relokalisasi
- Pipeline suara: Silero VAD -> faster-whisper base -> Qwen2.5 1.5B (Q4_K_M via Ollama) -> JSON intent -> goal Nav2
- Robot berhenti saat inferensi suara berjalan

## ATURAN KERJA
1. Diskusi dulu, eksekusi kemudian. Untuk tiap tugas: jelaskan rencana, tunggu persetujuan saya.
2. Sebelum perintah yang menyentuh disk/boot (dd, mkfs, parted, cmdline.txt, fstab, config.txt, EEPROM), tampilkan perintah lengkap + risikonya, lalu tunggu persetujuan eksplisit.
3. Verifikasi setiap langkah (tampilkan output cek), jangan mengklaim berhasil tanpa bukti.
4. Kerjakan satu tugas per waktu. Catat semua perubahan sistem di file LOG_SETUP.md.
5. Gunakan paket resmi/LTS yang stabil, beri tahu kalau ada yang deprecated.
6. Jawab dalam Bahasa Indonesia.
