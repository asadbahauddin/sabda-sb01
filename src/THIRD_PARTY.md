# Paket pihak ketiga (tidak di-commit, di-clone di Pi)

| Paket | Sumber | Versi dipakai | Lokasi di Pi |
|---|---|---|---|
| YDLidar-SDK | https://github.com/YDLIDAR/YDLidar-SDK | `master` @ `bb4296c` (2026-12-21) | `~/third_party/YDLidar-SDK`, install `/usr/local` |
| ydlidar_ros2_driver | https://github.com/YDLIDAR/ydlidar_ros2_driver | PR #66 @ `b567ce4` (perbaikan Jazzy) | `~/sabda_ws/src/ydlidar_ros2_driver` (branch lokal `sabda-jazzy`) |

Tag SDK v1.0.4 terlalu lama untuk driver PR #66 (tidak ada `setWorkMode`, `setEnableDebug`, `LidarPropIntenstiyBit`), jadi dipakai SDK `master`.

## Cara memasang ulang
```sh
mkdir -p ~/third_party && cd ~/third_party
git clone https://github.com/YDLIDAR/YDLidar-SDK.git && cd YDLidar-SDK && git checkout bb4296c
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF -DBUILD_TEST=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON
cmake --build build -j4 && sudo cmake --install build

cd ~/sabda_ws/src
git clone https://github.com/YDLIDAR/ydlidar_ros2_driver.git && cd ydlidar_ros2_driver
git fetch origin pull/66/head:pr66 && git checkout -B sabda-jazzy b567ce4
cd ~/sabda_ws && colcon build --packages-select ydlidar_ros2_driver sabda_bringup
```
(`BUILD_TEST=OFF` wajib: test SDK memakai C++11 dan bentrok dengan gtest sistem yang butuh C++14.)

udev: `/etc/udev/rules.d/99-ydlidar.rules` (salinan di `pi/etc/udev/rules.d/`).
