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

⭐⭐ 为什么不传 camera_namespace：
   厂商 rs_launch.py 的默认值是：
     camera_name      = 'camera'
     camera_namespace = 'camera'
   节点内部会再拼一层 camera_name，所以最终话题是：
     /camera/camera/color/image_raw     ← ✅ 两重 camera

   如果传 camera_namespace='/camera/camera'（带前导斜杠且已含 camera），
   话题会变成：
     /camera/camera/camera/color/image_raw   ← ❌ 三重，订阅者收不到

   ⭐ 所以这里【不传】 camera_namespace，全用厂商默认值。
     话题前缀固定是 /camera/camera。
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from ament_index_python.packages import get_package_share_directory
import os

# ⭐ 相机话题前缀（厂商默认 camera_namespace=camera + camera_name=camera）
CAMERA_TOPIC_PREFIX = '/camera/camera'


def generate_launch_description():
    color_profile = LaunchConfiguration('color_profile')
    depth_profile = LaunchConfiguration('depth_profile')
    target_fps = LaunchConfiguration('target_fps')
    drop_warmup_sec = LaunchConfiguration('drop_warmup_sec')
    enable_depth = LaunchConfiguration('enable_depth')
    enable_imu = LaunchConfiguration('enable_imu')
    enable_infra = LaunchConfiguration('enable_infra')
    enable_sync = LaunchConfiguration('enable_sync')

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
            'drop_warmup_sec', default_value='15.0',
            description='丢帧检测预热秒数（AE/AGC 收敛期内不判丢帧）'),
        DeclareLaunchArgument(
            'depth_profile', default_value='424x240x15',
            description='深度流配置 宽x高x帧率（必须显式给，否则用驱动默认 848x480x30）'),
        DeclareLaunchArgument(
            'enable_depth', default_value='false',
            description='是否启用深度流（VM 带宽受限，默认关闭）'),
        DeclareLaunchArgument(
            'enable_imu', default_value='false',
            description='是否启用 IMU（gyro + accel，两者同时开关）'),
        DeclareLaunchArgument(
            'enable_infra', default_value='false',
            description='是否启用左右红外（双目原图，用于验证立体匹配）'),
        DeclareLaunchArgument(
            'enable_sync', default_value='false',
            description='是否启用多流时间戳对齐（开多路流时才有意义）'),

        # ⭐ ① 相机驱动（厂商的 launch）
        #    ⚠️ 不传 camera_namespace / camera_name，用厂商默认值
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(rs_launch),
            launch_arguments={
                'enable_color': 'true',
                'enable_depth': enable_depth,
                'enable_infra1': enable_infra,
                'enable_infra2': enable_infra,
                'enable_gyro': enable_imu,
                'enable_accel': enable_imu,
                'enable_sync': enable_sync,
                'rgb_camera.color_profile': color_profile,
                'depth_module.depth_profile': depth_profile,
            }.items(),
        ),

        # ⭐ ② 我们的监控节点：真实图像 → CameraStatus
        Node(
            package='mini_camera_real',
            executable='real_camera_monitor',
            name='real_camera_monitor',
            output='screen',
            parameters=[{
                'image_topic': CAMERA_TOPIC_PREFIX + '/color/image_raw',
                'target_fps': target_fps,
                'drop_warmup_sec': drop_warmup_sec,
            }],
        ),
    ])