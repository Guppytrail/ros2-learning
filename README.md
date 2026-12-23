# ROS 2 实操学习工作区

跟着《ROS 2 机器人工程实操教程》从零搭建的学习工作区。
以真实工程 **brain**（Jetson + Ubuntu 22.04 + ROS 2 Humble）为参照，
通过实操把 Linux / ROS 2 / 传感器 / 通信协议 / 工程实践的概念变具体。

---

## 📁 目录结构

```
ros2_ws/
├── src/
│   ├── mini_camera/          # Python 包：假相机，30 Hz 发 /camera/color/image_raw
│   └── mini_camera_cpp/      # C++ 包：同逻辑，用于抖动对比实验
├── learn_markdown/           # ⭐ 教材（目录 + 章节 + 实验 + 练习）
│   ├── 00_目录与大纲.md
│   ├── 第0篇_入门/
│   └── 附录/
└── .gitignore
```

---

## 🚀 快速开始

```bash
# ① 加载环境（每次新终端）
source /opt/ros/humble/setup.bash
source ~/ros2_ws/install/setup.bash

# ② 编译
cd ~/ros2_ws
colcon build --packages-select mini_camera
colcon build --packages-select mini_camera_cpp

# ③ 运行
ros2 run mini_camera camera_publisher
ros2 run mini_camera_cpp camera_publisher_cpp

# ④ 观察
ros2 topic list | grep camera
ros2 topic hz /camera/color/image_raw
ros2 topic echo /camera/color/image_raw --field header --once
```

---

## 📖 教材

从 [`learn_markdown/00_目录与大纲.md`](learn_markdown/00_目录与大纲.md) 开始。

**当前进度：** 第 0 篇「入门」完成（第 00~03 章，含 10 个实验）

| 篇 | 章节 | 状态 |
|---|---|---|
| 第 0 篇 入门 | 00 环境与工作区 / 01 构建系统 / 02 节点与执行器 / 03 话题与定时器 | ✅ |
| 第 1 篇 Linux 与运行时 | 04~08 | 🔶 进行中（第 05 章） |
| 第 2 篇 ROS 2 核心 | 09~14 | ⬜ |
| 第 3 篇 传感器接入 | 15~18 | ⬜ |
| 第 4 篇 工程实践 | 19~23 | ⬜ |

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

## 📝 记录

每个实验的预期结果和踩过的坑，都写在对应章节和
[`附录A_踩坑记录.md`](learn_markdown/附录/附录A_踩坑记录.md) 里。