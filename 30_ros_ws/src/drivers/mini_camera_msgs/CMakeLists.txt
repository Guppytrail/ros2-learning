cmake_minimum_required(VERSION 3.8)
project(mini_camera_msgs)

find_package(ament_cmake REQUIRED)
find_package(builtin_interfaces REQUIRED)
find_package(rosidl_default_generators REQUIRED)

# ⭐⭐ 核心：生成消息代码
rosidl_generate_interfaces(${PROJECT_NAME}
  "msg/CameraStatus.msg"
  "srv/ResetCamera.srv"
  DEPENDENCIES builtin_interfaces
)

ament_export_dependencies(rosidl_default_runtime)
ament_package()