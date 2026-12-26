"""Jalankan YDLIDAR X2 -> /scan.

ros2 launch sabda_bringup lidar.launch.py
TF base_link -> laser_frame: posisi (0,0,0.20 m) masih sementara; yaw = arah 0 deg LIDAR relatif ke depan
robot (rad, CCW positif). Di SABDA (dicek 2026-12-27): data X2 tercermin kiri-kanan (diperbaiki dengan
inverted: true di config) dan setelah itu 0 deg menghadap ke KANAN robot -> yaw = -pi/2.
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
        DeclareLaunchArgument('yaw', default_value='-1.5708'),
        Node(package='ydlidar_ros2_driver', executable='ydlidar_ros2_driver_node',
             name='ydlidar_ros2_driver_node', output='screen', emulate_tty=True,
             parameters=[LaunchConfiguration('params_file')]),
        Node(package='tf2_ros', executable='static_transform_publisher', name='tf_base_laser',
             arguments=['--x', '0', '--y', '0', '--z', '0.20', '--yaw', LaunchConfiguration('yaw'),
                        '--frame-id', 'base_link', '--child-frame-id', 'laser_frame']),
    ])
