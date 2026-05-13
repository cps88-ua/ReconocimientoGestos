import os
from glob import glob

from setuptools import find_packages, setup


package_name = 'gesture_teleop'

setup(
    name=package_name,
    version='0.1.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages', ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (os.path.join('share', package_name, 'launch'), glob(os.path.join('launch', '*.py'))),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='practica_3',
    maintainer_email='todo@example.com',
    description='Teleoperation node that maps laptop webcam hand gestures to Twist commands.',
    license='MIT',
    tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            'gesture_teleop = gesture_teleop.gesture_teleop_node:main',
        ],
    },
)
