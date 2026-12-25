"""启动 camera_publisher 节点，加载 config/camera.yaml 参数。

用法：
    ros2 launch mini_camera camera.launch.py

    # 覆盖参数文件
    ros2 launch mini_camera camera.launch.py params_file:=/path/to/my.yaml
"""
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def default_params_file(package_share):
    """在本工作区的源码目录里找 config/camera.yaml，找不到就用安装目录里的。

    ⭐ 为什么要这么写？
        --symlink-install 时 install/ 里是链接，
        但 colcon 只复制 data_files 里声明的文件，
        所以源码里的 config/camera.yaml 可能不在 install/ 里。
    """
    share = Path(package_share).resolve()

    # ① 源码目录（setup.py 存在）
    if (share / 'setup.py').is_file():
        candidate = share / 'config' / 'camera.yaml'
        if candidate.is_file():
            return str(candidate)

    # ② 从 install/ 回溯到 src/
    for parent in share.parents:
        if parent.name == 'install':
            source = parent.parent / 'src/drivers/mini_camera' / 'config' / 'camera.yaml'
            if source.is_file():
                return str(source)
            break

    # ③ 兜底：安装目录里的
    return str(share / 'config' / 'camera.yaml')


def generate_launch_description():
    params_file = LaunchConfiguration('params_file')

    return LaunchDescription([
        DeclareLaunchArgument(
            'params_file',
            default_value=default_params_file(
                get_package_share_directory('mini_camera')),
            description='参数 YAML 文件（默认用包内 config/camera.yaml）',
        ),
        LogInfo(msg=['[camera.launch] 参数文件: ', params_file]),
        Node(
            package='mini_camera',
            executable='camera_publisher',
            name='camera_publisher',
            output='screen',
            parameters=[params_file],          # ⭐ 关键：YAML 从这里传进去
        ),
    ])