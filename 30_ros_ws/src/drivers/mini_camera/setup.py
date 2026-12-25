import glob
import os
from setuptools import setup
from setuptools import find_packages, setup

package_name = 'mini_camera'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        # ⭐ 新增：安装 config/ 和 launch/ 目录
        (os.path.join('share', package_name, 'config'),
            glob.glob('config/*.yaml')),
        (os.path.join('share', package_name, 'launch'),
            glob.glob('launch/*.launch.py')),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='ubuntu',
    maintainer_email='ubuntu@todo.todo',
    description='TODO: Package description',
    license='TODO: License declaration',
    extras_require={
        'test': [
            'pytest',
        ],
    },
    entry_points={
        'console_scripts': [
            'camera_publisher = mini_camera.camera_publisher:main',
            'camera_subscriber = mini_camera.camera_subscriber:main'
        ],
    },
)
