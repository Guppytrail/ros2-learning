# mini_robot —— ROS 2 机器人工程复刻实践

> **目标**：以真实工程 **brain**（Jetson + Ubuntu 22.04 + ROS 2 Humble 的双臂移动机器人）
> 为蓝本，从零搭建一个**结构完整、可维护、可复刻的工程**。

---

## 📁 工程结构（对齐 brain）

```
mini_robot/
├── 00_docs/                    # 文档
├── 10_system/                  # 系统级配置（构建清单 / profile）
├── 30_ros_ws/                  # ⭐ ROS 2 工作区
│   └── src/
│       ├── drivers/            # ⭐ 传感器驱动
│       │   ├── mini_camera/        # 相机（Python）
│       │   └── mini_camera_cpp/    # 相机（C++）
│       ├── control/            # 运动控制（动作）
│       ├── vision/             # 视觉处理
│       ├── sim/                # 仿真
│       └── tool/               # 工具
├── 40_config/                  # 每台机器的配置（YAML / env）
├── 50_scripts/                 # ⭐ 运维脚本
│   ├── build_ws.sh             # 构建（三种模式）
│   └── start_camera.sh         # 启动相机
├── 60_services/                # systemd 服务
├── learn_markdown/             # ⭐ 教材（14 章 + 附录 + 实验脚本）
└── README.md
```

**⭐ 参照对象**：`jibot_ros2_opensource/`（brain 的工程）

---

## 🚀 快速开始

```bash
# ① 构建（三种模式）
./50_scripts/build_ws.sh                 # 全量
./50_scripts/build_ws.sh mini_camera     # 只编一个包
./50_scripts/build_ws.sh --clean         # 清理重建

# ② 加载环境
source /opt/ros/humble/setup.bash
source ~/mini_robot/30_ros_ws/install/setup.bash

# ③ 运行
ros2 run mini_camera camera_publisher
ros2 run mini_camera camera_subscriber

# ④ 观察
ros2 topic list | grep camera
ros2 topic hz /camera/color/image_raw
ros2 topic echo /camera/color/image_raw --field header --once
```

---

## 📖 教材

**从 [`learn_markdown/00_目录与大纲.md`](learn_markdown/00_目录与大纲.md) 开始。**

| 篇 | 章节 | 状态 |
|---|---|---|
| 第 0 篇 入门 | 第00~03章（环境/构建/节点/话题） | ✅ |
| 第 1 篇 Linux 与运行时 | 第04~08章（调度/实时/设备/网络/调试） | ✅ |
| 第 2 篇 ROS 2 核心 | 第09章 QoS、第10章 服务与动作 | ✅ |
| | 第11~14章（消息参数/时间/TF/DDS） | ⬜ |
| 第 3 篇 传感器接入 | 第15~18章 | ⬜ |
| 第 4 篇 工程实践 | 第19~23章 | 🔶 第23章已完成 |
| 附录 | A 踩坑记录 / C 结论核对 | ✅ |

**实验脚本**：`learn_markdown/实验脚本/第XX章_xxx/`（20 个，按章归档）

---

## 🛠 环境

| 项 | 值 |
|---|---|
| 系统 | Ubuntu 22.04.5 LTS |
| ROS | Humble |
| 内核 | 5.15.0-208-generic（非 RT） |
| CPU / 内存 | 2 vCPU / 3.8 GB（VMware） |
| 工具 | g++ 11.4.0 / cmake 3.22.1 / colcon |

---

## 📝 两个阶段的区别

| | 阶段一（第 0~10 章） | 阶段二（第 11 章起） |
|---|---|---|
| 目的 | 理解单个概念 | ⭐ **复刻工程** |
| 脚本位置 | `~/xxx.py` 家目录 | `50_scripts/` |
| 构建 | 手敲 colcon | `./build_ws.sh` |
| src | 平铺 | `drivers/` 分层 |
| 标准 | 能跑 | ⭐ **别人 clone 就能用** |

**⭐ 阶段一的实验脚本已归档到 `learn_markdown/实验脚本/`（不进工程代码）。**