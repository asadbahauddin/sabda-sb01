from glob import glob

from setuptools import setup

package_name = 'sabda_voice'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/launch', glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='asadbahauddin',
    description='Pipeline suara SABDA: Silero VAD + faster-whisper + NLU Qwen2.5',
    license='MIT',
    entry_points={
        'console_scripts': ['voice_node = sabda_voice.node:main'],
    },
)
