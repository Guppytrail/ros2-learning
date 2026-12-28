# mini_robot —— ROS 2 机器人工程复刻教程（配套工程）

**这是一本教程的配套工程。**

**载体**：以真实工程 **brain**（Jetson + Ubuntu 22.04 + ROS 2 Humble 的双臂移动机器人）
为蓝本，从零复刻的工程 `mini_robot`。

---

## 双重目标

| # | 目标 | 你会得到 |
|---|---|---|
| **①** | **知识学习** | 掌握 Linux / ROS 2 / 传感器 / 通信协议 / 工程实践的**编码开发知识** |
| **②** | ⭐ **思维建立** | 具备这类工程的**架构思维**和**开发模式** |

**⭐ 复刻工程是手段，"学会"才是目的：**

```
复刻 brain 的结构（30_ros_ws / 50_scripts / 60_services ...）
    ↓ 一边做，一边理解"为什么这么分层"
建立工程架构思维
    ↓
拿到任何类似的机器人工程，都能快速看懂、快速定位、知道该改哪
```

---

## 📁 工程结构（对齐 brain）

```
mini_robot/
├── 00_docs/                    # 文档
├── 10_system/                  # 系统级配置（构建清单 / profile）
├── 30_ros_ws/                  # ⭐ ROS 2 工作区
│   └── src/
│       ├── drivers/            # ⭐ 传感器驱动
│       │   ├── mini_camera/        # 假相机（教学用，发假数据）
│       │   ├── mini_camera_cpp/    # 假相机（C++ 版）
│       │   ├── mini_camera_msgs/   # ⭐ 自定义消息（CameraStatus/ResetCamera）
│       │   └── mini_camera_real/   # ⭐ 真实相机监控（RealSense D435i）
│       ├── control/            # 运动控制（动作）
│       ├── vision/             # 视觉处理
│       ├── sim/                # 仿真
│       └── tool/               # 工具
├── 40_config/                  # 每台机器的配置（YAML / env）
│   ├── host.env                # 主机标识（域号/型号）
│   ├── setup_env.sh            # ⭐ 统一环境入口
│   └── realsense.yaml          # ⭐ 真实相机参数（域/分辨率/深度开关）
├── 50_scripts/                 # ⭐ 运维脚本（不编译，直接执行）
│   ├── build_ws.sh             # 构建（4 种模式）
│   └── bringup/                # ⭐ 启动相关（学 brain 的分目录）
│       ├── start_camera.sh     #   假相机启动
│       ├── start_realsense.sh  #   ⭐ 真相机启动（监督者模式）
│       └── camera_watchdog.py  #   ⭐ 看门狗（数据停滞→触发重启）
├── 60_services/                # systemd 服务模板
│   ├── mini-camera.service     #   假相机（第21章教学用）
│   └── mini-realsense.service  #   ⭐ 真相机（含看门狗）
├── learn_markdown/             # ⭐ 教材（16 章 + 附录 + 实验脚本）
└── README.md
```

**⭐ 参照对象**：`jibot_ros2_opensource/`（brain 的工程）

---

## 🗂 文件分类：哪些要编译，哪些不要

**⭐⭐ 这是本工程最容易混淆的地方。四类文件，界限分明：**

| 类型 | 位置 | 要编译吗 | 进 git 吗 | 举例 |
|---|---|---|---|---|
| **① ROS 包** | `30_ros_ws/src/` | ✅ **要 `colcon build`** | ✅ | `mini_camera/`、`mini_camera_real/` |
| **② 运行脚本** | `50_scripts/` | ❌ 不用 | ✅ | `start_realsense.sh`、`camera_watchdog.py` |
| **③ 配置文件** | `40_config/` | ❌ 不用 | ✅ | `realsense.yaml`、`host.env` |
| **④ 服务定义** | `60_services/` | ❌ 不用 | ✅ | `mini-realsense.service` |

### ⭐ 判断标准

```
能被 `ros2 run <包名> <可执行>` 调用   → ① ROS 包（要编译）
只能 `bash xxx.sh` / `python3 xxx.py`  → ② 运行脚本（不编译）
被脚本读来读去的数据文件              → ③ 配置
被 systemd 用的 .service 文件         → ④ 服务
```

### ⭐⭐ 三类容易混淆的文件分别在哪

| 容易混淆的 | 正确位置 | 错误位置（别放这） |
|---|---|---|
| **教材实验脚本**（读者跟着做） | `learn_markdown/实验脚本/` | ❌ 不要放 `50_scripts/` |
| **临时调试脚本**（用完即删） | `/tmp/` | ❌ 不要进 git |
| **生产运行脚本**（服务调用） | `50_scripts/bringup/` | ❌ 不要放 `learn_markdown/` |

**⭐⭐ 一句话：**
> **`50_scripts/` 放的是"服务运行时要用的东西"，
> `learn_markdown/实验脚本/` 放的是"读者学习时会敲的东西"。
> 两者长得像，但生命周期完全不同。**

### ⭐⭐⭐ 编译产物去哪了（不进 git）

```
30_ros_ws/build/      ← colcon 编译中间产物（.gitignore）
30_ros_ws/install/    ← colcon 安装产物（.gitignore）
                        ├── lib/<包名>/<可执行>       ← 入口脚本
                        ├── lib/python3.10/...        ← .egg-link 符号链接
                        └── share/<包名>/launch/      ← launch 文件副本
50_scripts/bringup/__pycache__/   ← py_compile 缓存（.gitignore）
```

### ⭐⭐ 服务文件的两份副本

```
60_services/mini-realsense.service      ← 工程里的模板（git 跟踪，可 review）
        ↓ sudo cp 安装
/etc/systemd/system/mini-realsense.service  ← 系统里的生效副本（不进 git）
```

**改工程里的模板后，必须重新 `sudo cp` + `sudo systemctl daemon-reload`，否则改的不生效。**

---

## 📦 第三方源码（vendor）说明

### ⭐ 为什么有些包在 git 里，有些不在

| 类型 | 例子 | 进 git? | 为什么 |
|---|---|---|---|
| **我们写的** | `mini_camera*` | ✅ | 自己的代码，要版本管理 |
| **第三方源码** | `realsense-ros/` (94 MB) | ❌ **不进** | 体积大、可重新下载、不是我们的代码 |

### ⭐ 新克隆后怎么获取第三方源码

```bash
./50_scripts/setup/fetch_vendor.sh          # 下载所有缺失的
./50_scripts/setup/fetch_vendor.sh --check  # 只检查不下载
```

### ⭐⭐ 版本矩阵（重要！编译前必看）

| 包 | 版本 | 依赖 |
|---|---|---|
| **`realsense-ros`**（源码，工作区） | **4.59.2** | `librealsense2 >= 2.59.0` |
| **`librealsense2`**（SDK，apt 装） | **2.59.2** | — |
| `ros-humble-realsense2-camera`（apt 装） | 4.59.2 | 被工作区版本覆盖 |

**⚠️ 版本必须匹配：**
```
realsense-ros 4.60.0  →  需要 librealsense2 2.60.0（截至 2026-12 未发布）
realsense-ros 4.59.2  →  需要 librealsense2 >= 2.59.0  ← ✅ 我们用的
```

**⭐⭐ 验证命令：**
```bash
# SDK 版本
dpkg -l ros-humble-librealsense2 | tail -1

# 源码要求的版本
grep 'find_package(realsense2 ' \
    30_ros_ws/src/drivers/realsense-ros/realsense2_camera/CMakeLists.txt

# 当前生效的是哪份
source ~/mini_robot/40_config/setup_env.sh
ros2 pkg prefix realsense2_camera
#   工作区版: ~/mini_robot/30_ros_ws/install/realsense2_camera  ← 优先
#   apt 版:   /opt/ros/humble                                   ← 被覆盖
```

### ⭐⭐⭐ 为什么 SDK 在系统，wrapper 在工作区

```
SDK（librealsense2.so）:
    Intel 在 Linux 上只通过 ROS apt 分发（GitHub Releases 只有 Windows exe）
    → 只能装在系统：/opt/ros/humble/lib/x86_64-linux-gnu/

ROS wrapper（realsense2_camera）:
    源码放在工作区 → 我们编译 → overlay 优先于 apt 版本
    → 只有一份生效（工作区那份）
```

**⭐ 对比 Orbbec（brain）：他们把 SDK 预编译库（14MB×2架构）直接塞进 ROS 仓库，
所以能"一个目录搞定"。RealSense 没这么做。**

### ⭐ 编译

```bash
# 第一次：下载源码
./50_scripts/setup/fetch_vendor.sh

# 编译（约 2.5 分钟，2 核）
cd 30_ros_ws && source /opt/ros/humble/setup.bash
colcon build --packages-up-to realsense2_camera --cmake-args -DCMAKE_BUILD_TYPE=Release
```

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

## 📝 两个阶段

| | 阶段一（第 0~10 章） | 阶段二（第 11 章起） |
|---|---|---|
| 目的 | 理解单个概念 | ⭐ **组织成工程** |
| 脚本位置 | `~/xxx.py` 家目录 | `50_scripts/` |
| 构建 | 手敲 colcon | `./build_ws.sh` |
| src | 平铺 | `drivers/` 分层 |
| 标准 | 能跑 | ⭐ **别人 clone 就能用** |

**⭐ 阶段一的实验脚本已归档到 `learn_markdown/实验脚本/`（不进工程代码）。**