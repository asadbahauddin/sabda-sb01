# Robot SABDA (SB-01)

Robot pengantar dokumen indoor — skripsi *"Implementasi Speech Recognition dan NLU Berbasis LLM pada Robot Pengantar Dokumen untuk Navigasi Otonom Indoor"*.
Teknik Mekatronika, Universitas Trunojoyo Madura.

## Isi repo
| Path | Isi |
|---|---|
| `LOG_SETUP.md` | Log semua perubahan sistem (perintah, verifikasi, rollback) |
| `CLAUDE.md` | Konteks proyek: hardware, software, aturan kerja |
| `pi/` | Salinan file konfigurasi sistem Raspberry Pi 5 yang diubah |
| `src/` | Paket ROS2 (repo ini sekaligus workspace `~/sabda_ws` di Pi) |

## Platform
- Raspberry Pi 5 8GB, Ubuntu Server 24.04 (boot dari SSD NVMe via USB 3.0)
- ROS2 Jazzy, Nav2, slam_toolbox, robot_localization
- STM32 Nucleo F446RE (firmware real-time) via UART
