# 第 21 章 部署与 systemd

> 篇：第 4 篇 工程实践 | 前置：第 10 章
> brain 对应：`60_services/units/jibot-camera.service`（20 行）、`deploy_services.py`（487 行）

## 一、学习目标

- [ ] 说清"手动跑脚本"和"systemd 服务"的区别
- [ ] 会写一个 systemd service 文件（8 个关键配置）
- [ ] 理解 `Restart=on-failure` / `KillMode` / `KillSignal` 的作用
- [ ] ⭐ 能验证"崩溃自动重启"
- [ ] 知道 `User` + `SupplementaryGroups` 的权限设计

---

## 二、概念

### 2.1 ⭐ 为什么要 systemd 服务

| | 手动跑脚本 | systemd 服务 |
|---|---|---|
| 启动 | 人敲命令 | ⭐ **开机自动** |
| 崩溃 | ❌ 就一直死着 | ⭐ **自动重启** |
| 日志 | 终端里滚走 | ⭐ **journalctl 持久化** |
| 停止 | Ctrl+C | `systemctl stop`（可被其他脚本调用） |
| 依赖 | 无 | ⭐ **可以声明"等网络就绪再启动"** |

**⭐⭐ 核心价值：把"人盯着"变成"系统托管"。**

### 2.2 ⭐⭐ brain 的 `jibot-camera.service`（20 行）

```ini
[Unit]
Description=Jibot Orbbec Gemini 335Lg GMSL2 Camera (ROS2 Humble, OrbbecSDK_ROS2)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=user
Group=user
SupplementaryGroups=video dialout
Environment=HOME=/home/user
ExecStart=@JIBOT_WS@/50_scripts/bringup/start_camera.sh
Restart=on-failure
RestartSec=5
KillMode=mixed
KillSignal=SIGINT
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
```

### 2.3 八个关键配置（逐个解释）

| # | 配置 | 作用 | 不写会怎样 |
|---|---|---|---|
| 1 | `After=network-online.target` | 等网络就绪 | 可能网络没起来就启动失败 |
| 2 | `Type=simple` | 命令前台运行 | 一般用 simple |
| 3 | **`User=user`** | ⭐ **普通用户运行** | 默认 root（危险） |
| 4 | **`SupplementaryGroups=video dialout`** | ⭐⭐ **补充硬件组** | 没权限读 `/dev/video*` |
| 5 | `Environment=HOME=...` | 设置 HOME | Python 找不到 `~/.local` |
| 6 | **`ExecStart=.../start_camera.sh`** | ⭐ **调用脚本** | systemd 里写不下复杂逻辑 |
| 7 | **`Restart=on-failure`** | ⭐ **崩溃自动重启** | 挂了就一直死着 |
| 8 | **`RestartSec=5`** | 重启前等 5 秒 | 密集重启会刷爆日志 |

### 2.4 ⭐⭐ `KillMode` 和 `KillSignal`

| 配置 | 值 | 含义 |
|---|---|---|
| **`KillMode`** | `mixed` | ⭐ **主进程**收到 `KillSignal`；**子进程**收到 SIGKILL |
| | `control-group` | 全组收到 `KillSignal`（默认） |
| | `process` | 只杀主进程 |
| **`KillSignal`** | **`SIGINT`** | ⭐ **用 Ctrl+C 那种信号**（脚本的 trap 能捕获） |
| | `SIGTERM`（默认） | |

**⭐⭐ 为什么 brain 用 `KillSignal=SIGINT`：**
```
我们的 start_camera.sh 里 trap 的是 INT/TERM
    ↓
systemd 默认发 SIGTERM → 也能捕获
    ↓
但 SIGINT 更"温和"（等价 Ctrl+C）
    ↓
⭐ 让脚本走完整的"优雅关闭"流程
```

### 2.5 ⭐⭐ 权限设计：为什么不用 root

```
系统级服务默认以 root 运行
    ↓
⚠️ 但相机驱动不需要 root
    ↓
⭐⭐ 用 User=user + SupplementaryGroups=video
    ↓
普通用户 + video 组 → 能读 /dev/video*
    ↓
⭐ 最小权限原则（安全）
```

**⭐ 这和 brain 的 `40_hardware.sh`（usermod -aG video）是同一套设计。**

---

## 三、brain 工程对照

### 3.1 服务清单（19 个服务）

```
60_services/units/
├── jibot-camera.service          (20 行)   ← 相机
├── jibot-lidar.service           (16 行)   ← 雷达
├── jibot-lidar-pc2.service       (15 行)   ← 点云转换
├── jibot-force.service           (18 行)   ← 六维力
├── jibot-frame.service           (20 行)   ← TF
├── jibot-hand.service            (28 行)   ← 灵巧手
├── jibot-healthcheck.service     (21 行)   ← 健康检查
├── jibot-head-turn.service       (22 行)   ← 云台
├── jibot-voice-agent.service     (24 行)   ← 语音
├── ...
└── 19 个服务
```

**⭐⭐ 每个服务都遵循同一个模式：**
```
调用 50_scripts/ 里的脚本
    ↓
Restart=on-failure
    ↓
User=user + SupplementaryGroups
```

### 3.2 部署脚本（`deploy_services.py`，487 行）

**⭐ brain 不是手动 `cp` 服务文件，而是用 Python 脚本部署：**
```
读 60_services/profiles/*.json（哪台机器要哪些服务）
    ↓
替换 @JIBOT_WS@ 占位符
    ↓
生成 /etc/systemd/system/jibot-*.service
    ↓
systemctl daemon-reload + enable + start
```

**⭐⭐ 这就是"多机器部署"的工程做法：**
| 机器 | 服务组合 |
|---|---|
| 开发机 | camera + lidar + frame |
| 整机 | 全部 19 个 |
| 小脑 | arm + hand |

---

## 四、实验

### 实验 21.1 ⭐ 写一个 systemd 服务

**目的**：把一个脚本变成"开机自启、崩溃重启"的服务。

**文件**（`60_services/mini-camera.service`）：

```ini
[Unit]
Description=Mini Robot Camera (ROS 2 Humble, fake camera publisher)
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=ubuntu
Group=ubuntu
SupplementaryGroups=video
Environment=HOME=/home/ubuntu
ExecStart=/home/ubuntu/mini_robot/50_scripts/start_camera.sh
Restart=on-failure
RestartSec=5
KillMode=mixed
KillSignal=SIGINT
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
```

**安装：**
```bash
sudo cp ~/mini_robot/60_services/mini-camera.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl start mini-camera
```

**判据**：`systemctl status mini-camera` 显示 `active (running)`。

---

### 实验 21.2 ⭐⭐⭐ 验证"崩溃自动重启"（核心）

**目的**：亲眼看到 `Restart=on-failure` 生效。

**步骤：**
```bash
# ① 记下当前 PID
pgrep -f 'lib/mini_camera/camera_publisher'

# ② ⭐ 强杀（模拟崩溃）
sudo kill -9 <上一步的PID>

# ③ 等 12 秒
sleep 12

# ④ 看状态
systemctl status mini-camera
```

**实测结果：**
```
● mini-camera.service
     Active: active (running) since Thu 2026-12-24 15:00:15 CST; 6s ago
   Main PID: 21736 (bash)                    ← ⭐ 新进程
   CGroup:
     ├─21736 bash .../start_camera.sh
     ├─21756 .../ros2 run mini_camera camera_publisher
     └─21757 .../lib/mini_camera/camera_publisher    ← ⭐ 新的 camera_publisher

systemctl show mini-camera -p NRestarts
→ NRestarts=1                                ← ⭐ 重启计数 +1
```

**日志链条：**
```
15:00:10  Main process exited, code=exited, status=247
15:00:10  Failed with result 'exit-code'
15:00:15  Scheduled restart job, restart counter is at 1     ← ⭐ 5 秒后
15:00:15  Started Mini Robot Camera...
15:00:15  [camera] 已启动 PID=21756
```

**⭐⭐ 判据**：能解释"为什么 5 秒后才重启"（`RestartSec=5`）。

---

### 实验 21.3 优雅停止

**步骤：**
```bash
sudo systemctl stop mini-camera
sleep 2
ps aux | grep -c '[c]amera_publisher'      # 应为 0
journalctl -u mini-camera -n 6
```

**实测日志：**
```
Killing process 21765 (camera_publishe) with signal SIGKILL
Killing process 21766 (camera_publishe) with signal SIGKILL
Deactivated successfully
Stopped Mini Robot Camera
```

**⭐⭐ 判据**：
- 能解释"为什么子进程收到 SIGKILL"（`KillMode=mixed`）
- 能说出"主进程收到什么信号"（`KillSignal=SIGINT`）

---

### 实验 21.4 开机自启（可选）

```bash
sudo systemctl enable mini-camera
systemctl is-enabled mini-camera      # → enabled
# 重启 VM 验证
```

**⭐ 注意：`enable` 只影响下次开机，不影响当前运行。**

---

## 五、练习

### 5.1 自测题

**① 简答题**：为什么不直接在 `ExecStart` 里写 `ros2 run ...`，而要调用脚本？
<details><summary>答案</summary>
① systemd 的 `ExecStart` 只能写**一行**，而启动逻辑可能很长（加载环境、多进程管理）；
② ⭐ 脚本能做**优雅关闭**（trap 信号、SIGINT→SIGTERM→SIGKILL 分级），systemd 配置做不到；
③ 脚本可复用（手动跑、systemd 跑、CI 跑都用同一份）。
</details>

**② 简答题**：`SupplementaryGroups=video` 有什么用？
<details><summary>答案</summary>
给服务进程**补充** `video` 组权限，这样普通用户（`User=ubuntu`）也能访问 `/dev/video*` 设备。
⭐ 这是"不用 root 也能访问硬件"的正确做法（第 06 章讲的 udev 规则配套）。
</details>

**③ 简答题**：`Restart=on-failure` 和 `Restart=always` 有什么区别？
<details><summary>答案</summary>
- `on-failure`：只在**非零退出码**时重启（正常停止不重启）
- `always`：无论如何都重启（包括 `systemctl stop` 之后？不，stop 会阻止重启）
⭐ 相机服务用 `on-failure`：正常 stop 就不应该重拉。
</details>

**④ 简答题**：`KillMode=mixed` 的"mixed"指什么？
<details><summary>答案</summary>
停止服务时：
- **主进程**收到 `KillSignal`（这里是 SIGINT）→ 有机会优雅退出
- **子进程**收到 SIGKILL → 直接杀掉
⭐ 好处：主进程能清理，子进程不会变孤儿。
</details>

### 5.2 动手题

**①** 把 `mini-camera.service` 改成 `Restart=always`，观察区别。
<details><summary>提示</summary>
```bash
sudo sed -i 's/Restart=on-failure/Restart=always/' /etc/systemd/system/mini-camera.service
sudo systemctl daemon-reload
sudo systemctl restart mini-camera
# 然后 systemctl stop，观察是否又自动起来（应该不会，stop 会阻止）
```
</details>

**②** ⭐ 加一个 `dependencies`：让服务在 ROS 环境就绪后才启动。
<details><summary>提示</summary>
```ini
[Unit]
After=network-online.target
Wants=network-online.target
# ⭐ 如果依赖别的服务：
# After=mini-config.service
# Wants=mini-config.service
```
</details>

---

## 六、小结

1. **systemd 把"人盯着"变成"系统托管"**：开机自启、崩溃重启、日志持久化
2. **8 个关键配置**：`After` / `Type` / `User` / `SupplementaryGroups` / `Environment` / `ExecStart` / `Restart` / `RestartSec`
3. **⭐⭐ `ExecStart` 指向脚本** —— systemd 里写不下复杂启动逻辑
4. **⭐⭐ `SupplementaryGroups=video`** —— 不用 root 也能访问相机设备
5. **⭐⭐ `KillSignal=SIGINT`** —— 让脚本走完整的优雅关闭
6. **⭐ `KillMode=mixed`** —— 主进程优雅、子进程强杀
7. **实测自动重启**：`kill -9` 后 5 秒重启，`NRestarts` +1
8. **brain 有 19 个服务**，都遵循同一模式；用 `deploy_services.py` 按机器 profile 部署
