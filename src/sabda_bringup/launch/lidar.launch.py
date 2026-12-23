"""Jalankan YDLIDAR X2 -> /scan.

ros2 launch sabda_bringup lidar.launch.py
TF base_link -> laser_frame masih sementara (0,0,0.20 m); ganti setelah posisi LIDAR di robot diukur.
"""
import os
from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    params = os.path.join(get_package_share_directory('sabda_bringup'), 'config', 'ydlidar_x2.yaml')
    return LaunchDescription([
        DeclareLaunchArgument('params_file', default_value=params),
        Node(package='ydlidar_ros2_driver', executable='ydlidar_ros2_driver_node',
             name='ydlidar_ros2_driver_node', output='screen', emulate_tty=True,
             parameters=[LaunchConfiguration('params_file')]),
        Node(package='tf2_ros', executable='static_transform_publisher', name='tf_base_laser',
             arguments=['--x', '0', '--y', '0', '--z', '0.20',
                        '--frame-id', 'base_link', '--child-frame-id', 'laser_frame']),
    ])
