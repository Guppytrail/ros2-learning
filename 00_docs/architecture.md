# 工程架构

## 一、分层

目录组织对齐 brain 工程（`~/jibot_ros2_opensource`），便于把两边的结构相互对照。

```text
mini_robot/
├── 00_docs/          工程文档（本目录）
├── 10_system/        系统级配置（构建清单 / profile）
├── 30_ros_ws/        ROS 2 工作区
│   └── src/drivers/  传感器驱动包
├── 40_config/        本机配置（host.env / setup_env.sh / realsense.yaml）
├── 50_scripts/       build_ws.sh / bringup/ / diagnose/ / setup/
├── 60_services/      systemd 单元 + udev 规则
└── learn_markdown/   教材（独立 git 仓库，远端 Guppytrail/ros2-learning）
```

> 与 brain 的差异：mini_robot 没有 `20_sdk/`（第三方源码放 `50_scripts/setup/fetch_vendor.sh`
> 按版本拉取）和 `90_data/`（暂不录包，日志走 journal）。

## 二、包职责

| 包 | 语言 | 职责 | 是否上真机 |
|---|---|---|---|
| `mini_camera` | Python | 假相机：定时发合成图像，用于无硬件时验证链路 | 否 |
| `mini_camera_cpp` | C++ | 同上，C++ 实现，用于对照 Python 版的行为差异 | 否 |
| `mini_camera_msgs` | 接口 | `CameraStatus.msg`（四态健康状态）+ `ResetCamera.srv` | — |
| `mini_camera_real` | Python | 真机监控：订阅真实图像，发布 `CameraStatus` | **是** |
| `realsense2_camera` | vendor | Intel 官方驱动（4.59.2，由 `fetch_vendor.sh` 拉取） | — |

## 三、数据链

```text
D435i（USB3 直通）
   │  V4L2
   ▼
realsense2_camera ──► /camera/camera/color/image_raw
   │              └──► /camera/camera/depth/image_rect_raw
   │
   ▼
real_camera_monitor ──► /camera/status  (CameraStatus：四态 + 帧数 + 丢帧)
   │
   ▼
camera_watchdog ──► 判数据流是否停滞；停滞则 os._exit(20) 交给 systemd 重启
```

## 四、关键边界

三条约束决定了各模块能做什么、不能做什么：

1. **传感器只发原始数据** —— 不做滤波、不做标定。原因：下游的算法需求会变，
   原始数据一旦被加工就不可逆。
2. **监控只检测和报告，不直接控制硬件** —— `real_camera_monitor` 只发状态，
   不碰相机；`camera_watchdog` 只触发重启，不调相机参数。
3. **消费者只在健康时使用数据** —— 判断依据是 `CameraStatus.state` 与时间戳新鲜度，
   不是"话题有没有数据"。

## 五、话题与 QoS

| 话题 | 类型 | QoS |
|---|---|---|
| `/camera/camera/color/image_raw` | `sensor_msgs/Image` | `qos_profile_sensor_data`（BEST_EFFORT / KEEP_LAST 5） |
| `/camera/camera/depth/image_rect_raw` | `sensor_msgs/Image` | 同上 |
| `/camera/status` | `mini_camera_msgs/CameraStatus` | 默认可靠 |

> 注：传感器链用 BEST_EFFORT 而不是 RELIABLE —— 丢一帧比延迟一帧代价小。
> 这与控制指令链的取舍正好相反。
