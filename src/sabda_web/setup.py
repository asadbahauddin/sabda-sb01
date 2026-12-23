from glob import glob

from setuptools import setup

package_name = 'sabda_web'

setup(
    name=package_name,
    version='0.1.0',
    packages=[package_name],
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        ('share/' + package_name + '/web', glob('web/*')),
        ('share/' + package_name + '/launch', glob('launch/*.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='asadbahauddin',
    description='Web uji dan kalibrasi robot SABDA',
    license='MIT',
    entry_points={'console_scripts': ['sabda_web = sabda_web.main:main']},
)
