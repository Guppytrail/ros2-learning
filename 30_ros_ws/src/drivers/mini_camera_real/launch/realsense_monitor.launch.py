"""启动 D435i 相机 + 真实相机监控节点

用法：
    ros2 launch mini_camera_real realsense_monitor.launch.py

    # 覆盖参数
    ros2 launch mini_camera_real realsense_monitor.launch.py \
        color_profile:=640x480x10 target_fps:=10.0
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
import os


def generate_launch_description():
    color_profile = LaunchConfiguration('color_profile')
    target_fps = LaunchConfiguration('target_fps')

    # ⭐ 引入 realsense2_camera 的官方 launch
    rs_launch = os.path.join(
        get_package_share_directory('realsense2_camera'), 'launch', 'rs_launch.py')

    return LaunchDescription([
        DeclareLaunchArgument(
            'color_profile', default_value='424x240x30',
            description='彩色流配置 宽x高x帧率'),
        DeclareLaunchArgument(
            'target_fps', default_value='30.0',
            description='监控节点的目标帧率（用于判断丢帧/DEGRADED）'),

        # ⭐ 相机驱动
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(rs_launch),
            launch_arguments={
                'enable_color': 'true',
                'enable_depth': 'false',
                'enable_infra1': 'false',
                'enable_infra2': 'false',
                'enable_gyro': 'false',
                'enable_accel': 'false',
                'enable_sync': 'false',
                'rgb_camera.color_profile': color_profile,
            }.items(),
        ),

        # ⭐ 我们的监控节点：真实图像 → CameraStatus
        Node(
            package='mini_camera_real',
            executable='real_camera_monitor',
            name='real_camera_monitor',
            output='screen',
            parameters=[{
                'image_topic': '/camera/camera/color/image_raw',
                'target_fps': target_fps,
            }],
        ),
    ])