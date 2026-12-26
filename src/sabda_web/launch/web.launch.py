"""stm32_bridge + web uji & kalibrasi + LIDAR (YDLIDAR X2 -> /scan, ditampilkan di tab Sensor).

ros2 launch sabda_web web.launch.py          -> http://sabda:8080
Password: ~/.config/sabda_web/password (chmod 600).
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node

# Kalibrasi aki 2 titik (multimeter vs PA4 ADC): 25,1 V @ 2,140 V dan 24,0 V @ 2,075 V
# V_aki = BATT_RATIO * V_PA4 + BATT_OFFSET. Kemiringan > 11 karena zener 3V3 bocor di PA4.
BATT_RATIO = 16.92
BATT_OFFSET = -11.12
# Arah 0 deg LIDAR relatif ke depan robot (rad, CCW +), setelah inverted: true di ydlidar_x2.yaml
LIDAR_YAW = -1.5708
# Nama posisi untuk US1..US5 (urutan konektor di PCB), dicek fisik 2026-12-27
US_NAMES = ['right', 'front', 'front_right', 'front_left', 'left']


def generate_launch_description():
    return LaunchDescription([
        Node(package='stm32_bridge', executable='stm32_bridge', name='stm32_bridge', output='screen',
             parameters=[{'port': '/dev/ttyAMA0', 'baudrate': 230400, 'ultrasonic_names': US_NAMES,
                          'batt_ratio': BATT_RATIO, 'batt_offset_v': BATT_OFFSET}]),
        Node(package='sabda_web', executable='sabda_web', name='sabda_web', output='screen',
             parameters=[{'host': '0.0.0.0', 'port': 8080, 'ultrasonic_names': US_NAMES,
                          'lidar_yaw': LIDAR_YAW}]),
        # LIDAR ikut jalan; kalau LIDAR tidak tercolok, node driver gagal tapi web tetap jalan
        IncludeLaunchDescription(PythonLaunchDescriptionSource(os.path.join(
            get_package_share_directory('sabda_bringup'), 'launch', 'lidar.launch.py')),
            launch_arguments={'yaw': str(LIDAR_YAW)}.items()),
    ])
