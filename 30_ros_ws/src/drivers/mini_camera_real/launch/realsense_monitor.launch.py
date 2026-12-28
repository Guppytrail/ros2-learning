"""启动 D435i 相机 + 真实相机监控节点

用法：
    ros2 launch mini_camera_real realsense_monitor.launch.py

    # 覆盖参数
    ros2 launch mini_camera_real realsense_monitor.launch.py \
        color_profile:=640x480x10 target_fps:=10.0

⭐ 设计说明：
   本包【没有相机驱动代码】，相机驱动来自 apt 装的 realsense2_camera。
   这个 launch 文件的作用是【编排】：
     ① 引入厂商的 rs_launch.py（相机驱动）
     ② 启动我们自己的 real_camera_monitor（监控）

⭐⭐ 为什么要有这个 launch 文件？
   如果 start_realsense.sh 直接调 realsense2_camera 的 rs_launch.py，
   我们的 real_camera_monitor 就不会被启动 —— 服务里只有相机，没有监控。
   用这个 launch 文件把两者绑在一起，一个 launch 拉起完整相机栈。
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
    enable_depth = LaunchConfiguration('enable_depth')
    camera_ns = LaunchConfiguration('camera_namespace')

    # ⭐ 引入 realsense2_camera 的官方 launch（那个才是真正的相机驱动）
    rs_launch = os.path.join(
        get_package_share_directory('realsense2_camera'), 'launch', 'rs_launch.py')

    return LaunchDescription([
        DeclareLaunchArgument(
            'color_profile', default_value='424x240x30',
            description='彩色流配置 宽x高x帧率'),
        DeclareLaunchArgument(
            'target_fps', default_value='30.0',
            description='监控节点的目标帧率（用于判断丢帧/DEGRADED）'),
        DeclareLaunchArgument(
            'enable_depth', default_value='false',
            description='是否启用深度流（VM 带宽受限，默认关闭）'),
        DeclareLaunchArgument(
            'camera_namespace', default_value='/camera/camera',
            description='相机话题命名空间'),

        # ⭐ ① 相机驱动（厂商的 launch）
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(rs_launch),
            launch_arguments={
                'camera_namespace': camera_ns,
                'enable_color': 'true',
                'enable_depth': enable_depth,
                'enable_infra1': 'false',
                'enable_infra2': 'false',
                'enable_gyro': 'false',
                'enable_accel': 'false',
                'enable_sync': 'false',
                'rgb_camera.color_profile': color_profile,
            }.items(),
        ),

        # ⭐ ② 我们的监控节点：真实图像 → CameraStatus
        Node(
            package='mini_camera_real',
            executable='real_camera_monitor',
            name='real_camera_monitor',
            output='screen',
            parameters=[{
                'image_topic': [camera_ns, '/color/image_raw'],
                'target_fps': target_fps,
            }],
        ),
    ])