cmake_minimum_required(VERSION 3.8)
project(mini_camera_cpp)

if(CMAKE_COMPILER_IS_GNUCXX OR CMAKE_CXX_COMPILER_ID MATCHES "Clang")
  add_compile_options(-Wall -Wextra -Wpedantic)
endif()

# find dependencies
find_package(ament_cmake REQUIRED)
find_package(rclcpp REQUIRED)
find_package(sensor_msgs REQUIRED)

# ===== 编译目标（⭐ 这一段是 Python 包没有的）=====
add_executable(camera_publisher_cpp src/camera_publisher.cpp)
ament_target_dependencies(camera_publisher_cpp rclcpp sensor_msgs)

# ⭐ 新增：订阅者可执行
add_executable(camera_subscriber_cpp src/camera_subscriber.cpp)
ament_target_dependencies(camera_subscriber_cpp rclcpp sensor_msgs)

# ===== 安装（⭐ 让 ros2 run 能找到可执行）=====
install(TARGETS camera_publisher_cpp camera_subscriber_cpp
  DESTINATION lib/${PROJECT_NAME})

if(BUILD_TESTING)
  find_package(ament_lint_auto REQUIRED)
  set(ament_cmake_copyright_FOUND TRUE)
  set(ament_cmake_cpplint_FOUND TRUE)
  ament_lint_auto_find_test_dependencies()
endif()

ament_package()
