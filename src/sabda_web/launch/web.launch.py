"""stm32_bridge + web uji & kalibrasi.

ros2 launch sabda_web web.launch.py          -> http://sabda:8080
Password: ~/.config/sabda_web/password (chmod 600).
"""
from launch import LaunchDescription
from launch_ros.actions import Node

BATT_RATIO = 11.73   # V_aki / V_PA4; ulangi setelah kabel dirapikan
US_NAMES = ['front', 'front_right', 'front_left', 'right', 'left']   # US1..US5 di PCB


def generate_launch_description():
    return LaunchDescription([
        Node(package='stm32_bridge', executable='stm32_bridge', name='stm32_bridge', output='screen',
             parameters=[{'port': '/dev/ttyAMA0', 'baudrate': 230400, 'ultrasonic_names': US_NAMES,
                          # Kalibrasi aki 2026-12-26: multimeter 25,1 V / PA4 ADC 2,140 V
                          'batt_ratio': BATT_RATIO}]),
        Node(package='sabda_web', executable='sabda_web', name='sabda_web', output='screen',
             parameters=[{'host': '0.0.0.0', 'port': 8080, 'ultrasonic_names': US_NAMES}]),
    ])
