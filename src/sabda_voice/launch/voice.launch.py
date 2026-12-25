"""Jalankan voice_node dengan Python dari venv (faster-whisper ada di venv, bukan di Python sistem)."""
import os

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():
    venv = os.path.expanduser('~/sabda_venv/bin/python')
    return LaunchDescription([
        DeclareLaunchArgument('python', default_value=venv),
        DeclareLaunchArgument('model_asr', default_value='base'),
        DeclareLaunchArgument('wajib_kata_panggil', default_value='true'),
        Node(
            package='sabda_voice', executable='voice_node', name='voice_node', output='screen',
            prefix=[LaunchConfiguration('python'), ' '],
            parameters=[{
                'model_asr': LaunchConfiguration('model_asr'),
                'wajib_kata_panggil': ParameterValue(LaunchConfiguration('wajib_kata_panggil'), value_type=bool),
            }],
        ),
    ])
