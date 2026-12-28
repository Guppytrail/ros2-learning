# 第 21 章 部署与 systemd

> 篇：第 4 篇 工程实践 | 前置：第 10 章
> brain 对应：`60_services/units/jibot-camera.service`（20 行）、`deploy_services.py`（487 行）

## 一、学习目标

- [ ] 说清"手动跑脚本"和"systemd 服务"的区别
- [ ] 会写一个 systemd service 文件（8 个关键配置）
- [ ] 理解 `Restart=on-failure` / `KillMode` / `KillSignal` 的作用
- [ ] ⭐ 能验证"崩溃自动重启"
- [ ] 知道 `User` + `SupplementaryGroups` 的权限设计
- [ ] ⭐⭐ 理解 `Restart=on-failure` **管不了"卡死"**（进程活着但不出数据）
- [ ] ⭐⭐⭐ 会写**应用层看门狗**（数据停滞 → 非零退出 → 触发 systemd 重启）
- [ ] ⭐⭐ 会用 `wait -n` 做**监督者脚本**（相机 + 看门狗一起管）
- [ ] ⭐⭐ 知道**独占设备**（USB 相机）必须做**单实例保护**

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


---

## 五、⭐⭐⭐ 进阶：`Restart=on-failure` 管不了"卡死"

### 5.1 问题：进程活着 ≠ 系统健康

**实验 21.2 验证的是"进程崩溃 → 自动重启"：**
```bash
sudo kill -9 <pid>       # 进程被杀
    ↓
systemd 检测到退出 → 重启   ✅
```

**⭐⭐ 但真实故障更常见的是另一种：**

```
相机进程活着，但不再出数据
    ↓
systemd 看: "进程在跑，很健康"                ← ⚠️ 被骗了
    ↓
⭐ 用户看: "图像没了"
```

**⭐⭐⭐ 为什么会这样：**
```
① 进程卡在死循环 / 死锁
② DDS 连接断了但进程还在
③ USB 设备掉线但驱动没退出
④ 相机固件卡住

这些情况下，进程"活着"，Restart=on-failure 永远不触发。
```

### 5.2 三层防护

| 层 | 机制 | 检测什么 | 谁实现 |
|---|---|---|---|
| **第 1 层** | `Restart=on-failure` | 进程**退出** | systemd 内置 |
| **第 2 层** | `WatchdogSec=` + `sd_notify` | 进程**主循环转不转** | systemd 内置 |
| **第 3 层** | ⭐ **应用层看门狗** | **业务数据流不流动** | 要自己写 |

**⭐⭐ 我们选第 3 层（brain 的做法），因为：**
- 第 2 层只能检测"主循环卡住"，检测不到"循环在转但没数据"
- 第 3 层能检查**业务语义**（有没有新帧、时间戳推不推进）

### 5.3 brain 的看门狗（`camera_watchdog.py`，138 行）

**核心设计：**

```python
STARTUP_GRACE_SEC = 45      # ⭐ 启动宽限 45 秒（相机启动慢）
STALL_TIMEOUT_SEC = 5       # ⭐ 数据停滞 5 秒 → 判定卡死

class CameraWatchdog(Node):
    def __init__(self):
        # ⭐⭐ 订阅 CameraInfo 而不是 Image！
        #   订阅 Image 每秒要复制 640x480@30 = 27.6 MB/s 的 Python 内存，
        #   看门狗自己的负载会把图像话题拖慢，然后自己报警 —— 死循环
        self.create_subscription(CameraInfo, "/camera/color/camera_info", ...)

    def record_frame(self, stream, msg):
        now = time.monotonic()                        # ⭐ 单调时钟
        self.last_frame[stream] = now
        stamp = msg.header.stamp.sec * 1e9 + msg.header.stamp.nanosec
        # ⭐⭐ 要求时间戳【严格递增】：重复帧/乱序帧不能刷新计时器
        if self.last_header_stamp[stream] is None or stamp > self.last_header_stamp[stream]:
            self.last_header_stamp[stream] = stamp
            self.last_stamp_progress[stream] = now

    def check_streams(self):
        now = time.monotonic()
        # 第 1 层：启动宽限期不判
        if now - self.started <= STARTUP_GRACE_SEC:
            return
        # 第 2 层：从没收到 / 超过阈值没收到
        if age is None or age > STALL_TIMEOUT_SEC:
            failed.append(...)
        # ⭐ 第 3 层：收到了但时间戳不推进（僵尸帧）
        if now - last_stamp_progress > STALL_TIMEOUT_SEC:
            failed.append("timestamp_stalled")
        # ⭐ 自杀（非零退出码）
        os._exit(20)
```

**⭐⭐⭐ 三个精妙点：**

| # | 设计 | 为什么 |
|---|---|---|
| **①** | **订阅 `CameraInfo` 不订阅 `Image`** | 省 99% 带宽，看门狗不拖慢系统 |
| **②** | **要求 `header.stamp` 严格递增** | 防"僵尸帧"（DDS 重复投递旧帧看起来像在动） |
| **③** | **`os._exit(20)`** | 非零退出码 → 触发 `Restart=on-failure` |

### 5.4 监督者脚本：`wait -n`

**问题：看门狗死了要重启"整个相机栈"，不能只重启看门狗。**

**⭐⭐ brain 的解法：一个脚本同时管相机和看门狗，`wait -n`。**

```bash
# ① 启动相机
ros2 launch mini_camera_real realsense_monitor.launch.py ... &
CAMERA_PID=$!

# ② 启动看门狗
python3 camera_watchdog.py &
WATCHDOG_PID=$!

# ⭐⭐ 等【任意一个】退出
set +e
wait -n "$CAMERA_PID" "$WATCHDOG_PID"
FIRST_STATUS=$?
set -e

# ③ 判断谁退的
if ! kill -0 "$CAMERA_PID" 2>/dev/null; then
    CAMERA_STATUS=$FIRST_STATUS
    # ⭐ 相机服务应常驻：即使"正常退出"也强制重启
    [ "$CAMERA_STATUS" -ne 0 ] || CAMERA_STATUS=21
    exit "$CAMERA_STATUS"
fi
exit "$FIRST_STATUS"      # 看门狗退的，透传退出码
```

**⭐⭐ 为什么这样设计：**
```
看门狗发现停滞 → os._exit(20)
    ↓
wait -n 返回 20
    ↓
脚本 exit 20
    ↓
systemd: Restart=on-failure → 重启整个服务
    ↓
⭐ 相机 + 监控 + 看门狗 全部重新拉起
```

### 5.5 ⭐⭐ 三级关闭 + 进程组杀

**问题：卡死的进程不响应 SIGINT/SIGTERM。**

```bash
shutdown_all() {
    # 第 1 级：SIGINT（优雅）
    kill -INT "$CAMERA_PID"
    等 5 秒
    
    # 第 2 级：SIGTERM
    kill -TERM "$CAMERA_PID"
    等 2 秒
    
    # 第 3 级：⭐ SIGKILL【整个进程组】
    kill -KILL -"$CAMERA_PID"      # ⚠️ 负号 = 进程组
}
```

**⭐⭐ 为什么用负号（进程组）：**
```
supervisor → ros2 launch → realsense2_camera_node
                             ↑
                      被 SIGSTOP 冻住

只杀 ros2 launch：
    ros2 launch 收不到子进程退出 → 卡在等待
    → ⭐ 死锁（实测卡 30 秒+）

杀整个进程组：
    kill -KILL -$PGID
    → ⭐ 全组一起死，干净
```

**⭐ 前提：启动时用 `set -m` 让后台任务获得独立进程组。**

### 5.6 ⭐⭐ 单实例保护（独占设备必做）

**问题：两个相机进程抢同一个 USB 设备。**

```
USB 是独占设备
    ↓
两个 realsense2_camera_node 抢 /dev/video0
    ↓
两边都只拿到残缺数据（实测 30 Hz → 1.5 Hz）
    ↓
⭐⭐ 看门狗判定"停滞" → 无限重启
```

**两道防线：**

```bash
# ① flock 文件锁：防两个【脚本】同时启动
LOCKFILE="/tmp/mini-realsense.lock"
exec 200>"$LOCKFILE"
if ! flock -n 200; then
    echo "已有实例在运行，放弃" >&2
    exit 0
fi

# ② pgrep 检查：防【孤儿相机进程】（锁管不到的）
if pgrep -f '[r]ealsense2_camera_node' >/dev/null 2>&1; then
    echo "检测到已有相机进程，放弃启动" >&2
    exit 0        # ⭐ 用 0 不用 1，避免 systemd 重启风暴
fi
```

**⭐⭐ 为什么 `exit 0` 不是 `exit 1`：**
```
exit 1 → 失败 → Restart=on-failure → 重启 → 又冲突 → 重启风暴
exit 0 → 正常退出 → 不重启 → 服务 inactive（干净停下）✅
```

### 5.7 防重启风暴兜底

```ini
[Unit]
# ⭐ 5 分钟内最多重启 10 次
StartLimitIntervalSec=300
StartLimitBurst=10
```

**⭐⭐ 没有这个，相机不在时看门狗会无限触发重启（实测 88 次，烧 CPU + 刷爆日志）。**

**⭐ 超过限制后需要手动恢复：**
```bash
sudo systemctl reset-failed mini-realsense
sudo systemctl start mini-realsense
```

### 5.8 ⭐⭐⭐ 实测：完整闭环

**测试方法：`SIGSTOP` 冻住相机进程（模拟"进程活着但不干活"）**

```bash
CAM=$(pgrep -f '[r]ealsense2_camera_node' | head -1)
kill -STOP $CAM        # ⭐ 冻住，不是杀死
```

**实测日志：**
```
14:41:21  [CRITICAL] 相机数据流停滞: color=5.5s; frame_count=1882; 请求 systemd 重启
14:41:21  [camera-supervisor] 看门狗请求重启，status=20
14:41:26  [camera-supervisor] launch 忽略 SIGINT，改发 SIGTERM
14:41:26  systemd: Main process exited, code=exited, status=20/n/a
14:41:26  systemd: Failed with result 'exit-code'
14:41:31  systemd: Scheduled restart job, restart counter is at 1
14:41:31  systemd: Started ...（新实例）
```

**结果：**

| 指标 | 值 |
|---|---|
| **检测延迟** | 5.5 秒（`STALL_TIMEOUT_SEC`） |
| **关闭耗时** | 5 秒（三级关闭） |
| **重启等待** | 5 秒（`RestartSec`） |
| **⭐ 总恢复时间** | **约 10 秒** |
| **MainPID** | 8937 → 9204（新的） |
| **NRestarts** | 0 → 1 |
| **相机恢复** | 29.98 Hz ✅ |

**⭐⭐⭐ 关键对比：**

| 故障类型 | `Restart=on-failure` 单独 | 加看门狗 |
|---|---|---|
| 进程崩溃 | ✅ 重启 | ✅ 重启 |
| **进程卡死** | ❌ **永远发现不了** | ✅ **5 秒发现，10 秒恢复** |
| **僵尸帧**（时间戳不推进） | ❌ | ✅ |

### 5.9 完整服务文件（我们的版本）

```ini
[Unit]
Description=Mini Robot RealSense D435i Camera (supervisor + watchdog)
After=network-online.target
Wants=network-online.target
# ⭐ 防重启风暴
StartLimitIntervalSec=300
StartLimitBurst=10

[Service]
Type=simple
User=ubuntu
Group=ubuntu
# ⭐ 相机需要 video 组
SupplementaryGroups=video
Environment=HOME=/home/ubuntu
# ⭐ 指向监督者脚本（不是直接指向相机）
ExecStart=/home/ubuntu/mini_robot/50_scripts/bringup/start_realsense.sh

# ⭐ 崩溃/卡死自动重启
Restart=on-failure
RestartSec=5

# ⭐ 优雅关闭
KillMode=mixed
KillSignal=SIGINT
TimeoutStopSec=20

StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

**⭐⭐ 注意 `ExecStart` 指向的是**脚本**，不是 `ros2 launch`：**
```
.service → start_realsense.sh（监督者）
              ├── ros2 launch ...（相机 + 监控）
              └── camera_watchdog.py（看门狗）
```

### 5.10 ⭐ 文件放哪（工程结构）

```
50_scripts/
├── build_ws.sh                    构建脚本
└── bringup/                       ⭐ 启动相关（学 brain 的分目录）
    ├── start_camera.sh            假相机（第21章原服务）
    ├── start_realsense.sh         ⭐ 真相机（监督者）
    └── camera_watchdog.py         ⭐ 看门狗

60_services/
├── mini-camera.service            假相机服务
└── mini-realsense.service         ⭐ 真相机服务
```

**⭐⭐ 判断标准：**
```
能 ros2 run 调用的      → 30_ros_ws/src/（要编译）
只能 bash/python3 跑的  → 50_scripts/bringup/（不编译）
被 systemd 用的 .service → 60_services/
```

---


## 六、练习

### 6.1 自测题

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

**⑥ 简答题**：`Restart=on-failure` 为什么发现不了"进程卡死"？
<details><summary>答案</summary>
`Restart=on-failure` 只监视**进程退出事件**（exit code / signal）。
如果进程还活着（没退出），systemd 认为它健康，永远不会触发重启。
⭐ 卡死、死锁、DDS 断连、USB 掉线等情况下进程都还活着 —— 必须靠应用层看门狗。
</details>

**⑦ 简答题**：为什么看门狗要要求 `header.stamp` **严格递增**，而不是"收到消息就算活着"？
<details><summary>答案</summary>
因为 DDS 可能**重复投递旧帧**（RELIABLE QoS 的重传、或者缓存回放）。
如果"收到就算活着"，僵尸帧会让看门狗以为系统正常。
⭐ 要求时间戳严格递增，才能证明"相机真的在产新帧"，而不是在重复旧数据。
</details>

**⑧ 简答题**：单实例保护为什么用 `exit 0` 而不是 `exit 1`？
<details><summary>答案</summary>
`exit 1` → systemd 认为失败 → `Restart=on-failure` 触发重启 → 又冲突 → 又失败 → **重启风暴**。
`exit 0` → systemd 认为正常退出 → 不重启 → 服务 inactive（干净停下）。
⭐ 单实例冲突不是"需要重试的故障"，是"不该启动的环境问题"，所以应该安静退出。
</details>

### 6.2 动手题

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

**④** ⭐⭐ 把看门狗的 `STALL_TIMEOUT_SEC` 改成 2 秒，然后 `kill -STOP` 相机，看多久重启。
<details><summary>提示</summary>
```bash
MINI_CAMERA_STALL_TIMEOUT_SEC=2 sudo systemctl restart mini-realsense
CAM=$(pgrep -f '[r]ealsense2_camera_node' | head -1)
kill -STOP $CAM
```
⭐ 观察 journalctl 里从 STOP 到 restart 的秒数。
注意：改环境变量要在 service 里设 `Environment=`，不是命令行。
</details>

**⑤** ⭐⭐⭐ 给看门狗加一个"深度流"检查（`MINI_CAMERA_WATCH_STREAMS=color,depth`），
然后关闭深度流，看它报什么。
<details><summary>提示</summary>
```bash
# realsense.yaml 里 enable_depth: true
# 然后 script 会自动设 MINI_CAMERA_WATCH_STREAMS=color,depth
```
⭐ 如果只开彩色但监视了 depth，看门狗会报 `depth=never` → 退出。
⭐ 这说明**监视清单必须和实际启用的流一致**。
</details>

---

## 七、小结

**⭐⭐ 本章不止"写个服务文件"，而是三层防护：**

| 层 | 机制 | 检测什么 | 实测 |
|---|---|---|---|
| **第 1 层** | `Restart=on-failure` | 进程**退出** | ✅ 实验 21.2 |
| **第 2 层** | 应用层看门狗 | **数据流停滞** | ✅ 第七节，5.5 秒发现 |
| **第 3 层** | `StartLimit` | **重启风暴** | ✅ 88 次 → 10 次上限 |

**⭐⭐⭐ 一句话总结：**
> **`Restart=on-failure` 只能保证"进程在跑"，
> 看门狗才能保证"系统真的在工作"。**
> **而"进程在跑但系统没工作"恰恰是机器人最常见的故障形态。**

**⭐ 配套文件（都在 `50_scripts/bringup/`）：**
```
start_realsense.sh    监督者：相机 + 看门狗 + wait -n + 三级关闭 + 单实例保护
camera_watchdog.py    看门狗：数据停滞检测 + 时间戳推进检查
```

---


1. **systemd 把"人盯着"变成"系统托管"**：开机自启、崩溃重启、日志持久化
2. **8 个关键配置**：`After` / `Type` / `User` / `SupplementaryGroups` / `Environment` / `ExecStart` / `Restart` / `RestartSec`
3. **⭐⭐ `ExecStart` 指向脚本** —— systemd 里写不下复杂启动逻辑
4. **⭐⭐ `SupplementaryGroups=video`** —— 不用 root 也能访问相机设备
5. **⭐⭐ `KillSignal=SIGINT`** —— 让脚本走完整的优雅关闭
6. **⭐ `KillMode=mixed`** —— 主进程优雅、子进程强杀
7. **实测自动重启**：`kill -9` 后 5 秒重启，`NRestarts` +1
8. **brain 有 19 个服务**，都遵循同一模式；用 `deploy_services.py` 按机器 profile 部署
