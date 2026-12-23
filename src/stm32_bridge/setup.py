from setuptools import setup

package_name = 'stm32_bridge'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='asadbahauddin',
    description='Jembatan UART STM32 ke ROS2',
    license='MIT',
    entry_points={
        'console_scripts': ['stm32_bridge = stm32_bridge.node:main'],
    },
)
