# 第 21 章 部署与 systemd

> 篇：第 4 篇 工程实践｜前置：第 10 章
> brain 对应：`60_services/units/jibot-camera.service`（20 行）、`deploy_services.py`（487 行）

## 一、学习目标

- [ ] 区分"手动运行脚本"与"*systemd* 服务"两种执行方式
- [ ] 编写包含 8 个关键配置项的 *systemd* *service* 文件
- [ ] 解释 `Restart=on-failure`、*KillMode*、*KillSignal* 的语义
- [ ] 设计实验验证"崩溃自动重启"
- [ ] 说明 `User` 与 `SupplementaryGroups` 构成的权限模型
- [ ] 论证 `Restart=on-failure` 无法覆盖"进程存活但无数据输出"的故障
- [ ] 编写应用层 *watchdog*：数据停滞即非零退出，由此触发 *systemd* 重启
- [ ] 以 `wait -n` 构造监督者脚本，同时托管相机进程与 *watchdog*
- [ ] 为独占设备（USB 相机）实现单实例保护

---

## 二、概念

### 2.1 引入 *systemd* 服务的动因

*systemd* 是 Linux 的初始化系统与服务管理器，负责进程的启动、监督与回收。**把启动逻辑交由 *systemd* 托管，实质是将服务的生命周期从人工值守转移给系统。** 两种执行方式的差异见表 21-1。

**表 21-1　手动运行与托管运行的差异**

| 维度 | 手动运行脚本 | *systemd* 服务 |
|---|---|---|
| 启动方式 | 人工输入命令 | 开机自动启动 |
| 崩溃后行为 | 进程终止后不再恢复 | 自动重启 |
| 日志 | 仅在终端输出，随会话丢失 | 由 *journalctl* 持久化 |
| 停止方式 | Ctrl+C | `systemctl stop`，可被其他脚本调用 |
| 依赖关系 | 无表达手段 | 可声明"网络就绪后再启动" |

上表所列五项差异可归纳为一点：**手动运行只解决"此刻能否跑起来"，*systemd* 服务解决"长期能否跑下去"。**

### 2.2 brain 的 `jibot-camera.service`

该 *unit* 文件共 20 行，由 `[Unit]`、`[Service]`、`[Install]` 三节构成，分别承载依赖声明、进程与权限定义、开机启用行为。**三节的分工是确定的：`[Unit]` 声明依赖，`[Service]` 定义进程与权限，`[Install]` 决定开机启用方式。**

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

其中 `ExecStart` 的 `@JIBOT_WS@` 是工作空间占位符，部署阶段由脚本替换为实际路径。**因此该 *unit* 文件是部署产物，同一份模板可复用于不同机器。**

> 注：`[Install]` 节的 `WantedBy=multi-user.target` 只决定 `systemctl enable` 生成符号链接的位置，不参与运行期行为。

### 2.3 八个关键配置项

**八个配置项可归为三类：依赖与类型（1、2）、权限与运行环境（3～5）、启动与自恢复（6～8）。** 逐项含义见表 21-2。

**表 21-2　八个关键配置项的作用**

| 序号 | 配置 | 作用 | 缺省后果 |
|---|---|---|---|
| 1 | `After=network-online.target` | 等待网络就绪 | 网络未就绪即启动，可能失败 |
| 2 | `Type=simple` | 命令在前台运行 | 一般均取 `simple` |
| 3 | `User=user` | 以普通用户运行 | 缺省为 *root*，权限过大 |
| 4 | `SupplementaryGroups=video dialout` | 附加硬件设备组 | 无权读取 `/dev/video*` |
| 5 | `Environment=HOME=...` | 设定 `HOME` | Python 无法定位 `~/.local` |
| 6 | `ExecStart=.../start_camera.sh` | 调用启动脚本 | *unit* 文件容纳不下复杂逻辑 |
| 7 | `Restart=on-failure` | 异常退出后重启 | 进程终止后不再恢复 |
| 8 | `RestartSec=5` | 重启前等待 5 秒 | 密集重启快速耗尽日志与 CPU |

**其中 `User`、`SupplementaryGroups`、`Restart`、`RestartSec` 四项决定服务的安全边界与自恢复能力，是后续实验的主要对象。**

### 2.4 *KillMode* 与 *KillSignal*

服务停止时信号如何投递，由 *KillMode* 与 *KillSignal* 两个配置项共同决定，取值见表 21-3。

**表 21-3　停止服务时的信号投递语义**

| 配置 | 取值 | 含义 |
|---|---|---|
| *KillMode* | `mixed` | 主进程收到 `KillSignal`；子进程收到 `SIGKILL` |
| | `control-group` | 全组收到 `KillSignal`（缺省） |
| | `process` | 只终止主进程 |
| *KillSignal* | `SIGINT` | 等价于 Ctrl+C，脚本的 `trap` 可捕获 |
| | `SIGTERM`（缺省） | 缺省信号 |

**`KillMode` 的实质是信号在 *unit* 的 *cgroup* 内的投递范围。** brain 选用 `KillSignal=SIGINT` 的推理过程如下：

1. `start_camera.sh` 中 `trap` 捕获的是 `INT` 与 `TERM` 两类信号。
2. *systemd* 缺省发送 `SIGTERM`，脚本同样能够捕获。
3. `SIGINT` 与 Ctrl+C 等价，对脚本而言语义更温和。
4. 由此脚本得以走完完整的优雅关闭流程，而不被直接中断。

**结论：`KillMode=mixed` 与 `KillSignal=SIGINT` 的组合使主进程保有清理机会，子进程被强制回收，不会残留孤儿进程。**

### 2.5 权限设计：不以 *root* 运行

**相机服务不需要 *root* 权限，这是本节权限设计的出发点。** 推理过程如下：

1. *systemd* 系统级 *service* 缺省以 *root* 运行。
2. 相机驱动与图像读取并不需要 *root* 能力。
3. 以 `User=user` 与 `SupplementaryGroups=video` 将权限降至普通用户。
4. 普通用户加入 `video` 组后即可读取 `/dev/video*`。
5. 该配置符合最小权限原则，缩小了服务被利用后的影响范围。

**该设计与 brain 的 `40_hardware.sh`（`usermod -aG video`）属同一模型：设备访问权限由 *udev* 规则授予用户组，服务只继承该组。**

> 注：`SupplementaryGroups` 只补充附加组，不改变主组；主组仍由 `Group=` 指定。

---

## 三、brain 工程对照

### 3.1 服务清单

brain 以 *unit* 文件而非手工命令管理全部常驻进程，目录结构见图 21-1。

**图 21-1　服务清单结构（共 19 个）**

```
60_services/units/
├── jibot-camera.service (20 行) ← 相机
├── jibot-lidar.service (16 行) ← 雷达
├── jibot-lidar-pc2.service (15 行) ← 点云转换
├── jibot-force.service (18 行) ← 六维力
├── jibot-frame.service (20 行) ← TF
├── jibot-hand.service (28 行) ← 灵巧手
├── jibot-healthcheck.service (21 行) ← 健康检查
├── jibot-head-turn.service (22 行) ← 云台
├── jibot-voice-agent.service (24 行) ← 语音
├── ...
└── 19 个服务
```

**19 个 *unit* 文件遵循同一实现模式，见图 21-2。**

**图 21-2　服务文件的统一实现模式**

```
调用 50_scripts/ 目录下的启动脚本
  → Restart=on-failure
  → User=user + SupplementaryGroups=...
```

**一致性带来的直接收益是：新增设备只需复制一份 *unit* 文件并替换 `ExecStart`，运维语义保持不变。**

### 3.2 部署脚本

**brain 不采用手工 `cp` 部署 *unit* 文件，而由 `deploy_services.py`（487 行）按机器 profile 生成。** 部署流程见图 21-3。

**图 21-3　`deploy_services.py` 的部署流程**

```
读取 60_services/profiles/*.json（声明各机器所需服务）
  → 替换 @JIBOT_WS@ 占位符
  → 生成 /etc/systemd/system/jibot-*.service
  → systemctl daemon-reload + enable + start
```

各机器所需的服务组合见表 21-4。

**表 21-4　按 profile 划分的服务组合**

| 机器 | 服务组合 |
|---|---|
| 开发机 | camera + lidar + frame |
| 整机 | 全部 19 个 |
| 小脑 | arm + hand |

**由同一份源码按 profile 派生不同服务组合，是多机器部署的工程做法；手工拷贝无法保证多台机器的配置一致。**

> 注：`profiles/*.json` 与 *unit* 模板同属源码，任一变更都应触发重新部署，而不应在目标机上直接编辑 `/etc/systemd/system/` 下的文件。

---

## 四、实验

### 实验 21.1　编写 *systemd* 服务

**目的**：将脚本转换为"开机自启、崩溃重启"的服务。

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

**该实验确认 *unit* 文件可被 *systemd* 正确解析并接管进程。**

---

### 实验 21.2　验证崩溃自动重启

**目的**：观测 `Restart=on-failure` 的实际行为。

**步骤：**

```bash
# ① 记下当前 PID
pgrep -f 'lib/mini_camera/camera_publisher'

# ② 强杀（模拟崩溃）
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
   Main PID: 21736 (bash) ← 新进程
   CGroup:
     ├─21736 bash .../start_camera.sh
     ├─21756 .../ros2 run mini_camera camera_publisher
     └─21757 .../lib/mini_camera/camera_publisher ← 新的 camera_publisher

systemctl show mini-camera -p NRestarts
→ NRestarts=1 ← 重启计数 +1
```

**日志链条：**

```
15:00:10 Main process exited, code=exited, status=247
15:00:10 Failed with result 'exit-code'
15:00:15 Scheduled restart job, restart counter is at 1 ← 5 秒后
15:00:15 Started Mini Robot Camera...
15:00:15 [camera] 已启动 PID=21756
```

**判据**：说明重启延迟 5 秒的成因（`RestartSec=5`）。

**实测结论：`kill -9` 后服务在 5 秒后恢复，`NRestarts` 由 0 增至 1，主 PID 与子进程 PID 全部更换。**

完整的一次故障—重启时序见 图 21-7 与 表 21-12。

**图 21-7　`Restart=on-failure` 的重启时序与限流停手**

![图 21-7　36 秒重启周期与限流命中](../img/ch21_systemd_restart.png)

**表 21-12　一轮重启周期的时间构成（本项目实测）**

| 阶段 | 时长 | 由谁决定 |
|---|---|---|
| 启动宽限（期间不判死） | 25 s | 看门狗的 `startup_grace` |
| 判定失败 + 停止 | 5 s | 进程退出 / `TimeoutStopSec` |
| 重启延迟 | 5 s | `RestartSec=5` |
| *launch* 开销 | ~1 s | 进程启动 |
| **一轮合计** | **36 s** | — |

**关键：`StartLimitBurst` 必须与这个 36 秒周期匹配。**

`StartLimitIntervalSec=300` 配 `Burst=10` 时，300 秒内最多只能发生 8 轮，
阈值永远达不到——**限流形同虚设**。本项目实测：304 次重启、日志 15964 行、
占 journal 33.8%，而 `start-limit-hit` 命中 **0** 次。

改为 `Burst=3` 后，3 × 65 s = 195 s < 300 s，第 3~4 轮即停手，
`systemctl status` 显示 `start-limit-hit`，不再刷日志。

> 注：这是"阈值必须跟着实际时序算"的典型案例。**限流不是设了就有用。**

---

### 实验 21.3　优雅停止

**步骤：**

```bash
sudo systemctl stop mini-camera
sleep 2
ps aux | grep -c '[c]amera_publisher' # 应为 0
journalctl -u mini-camera -n 6
```

**实测日志：**

```
Killing process 21765 (camera_publishe) with signal SIGKILL
Killing process 21766 (camera_publishe) with signal SIGKILL
Deactivated successfully
Stopped Mini Robot Camera
```

**判据：**

- 说明子进程收到 `SIGKILL` 的原因（`KillMode=mixed`）。
- 说明主进程收到的信号（`KillSignal=SIGINT`）。

**结论：优雅关闭的实质是"主进程自行退出、子进程被强制回收"，二者由两个不同配置项分别控制。**

---

### 实验 21.4　开机自启（可选）

```bash
sudo systemctl enable mini-camera
systemctl is-enabled mini-camera # → enabled
# 重启 VM 验证
```

> 注意：`enable` 只影响下次开机，不改变当前运行状态；如需立即生效须另行 `start`。

**判据**：`systemctl is-enabled mini-camera` 输出 `enabled`。

---

## 五、进阶：`Restart=on-failure` 无法覆盖"卡死"故障

### 5.1 问题界定：进程存活不等于系统健康

实验 21.2 验证的是"进程崩溃即自动重启"这一路径，其事件链为：

1. 以 `kill -9` 强制终止进程。
2. *systemd* 检测到主进程退出。
3. `Restart=on-failure` 触发重启。

真实故障中更常见的是另一类形态：

1. 相机进程存活，但不再产出数据。
2. *systemd* 观测到"进程运行中"，判定服务健康。
3. 用户观测到"图像中断"，且系统不产生任何告警。

**两种观测的分歧，正是 `Restart=on-failure` 的能力边界。** 该类故障的成因可归为四类：

1. 进程陷入死循环或死锁。
2. DDS 连接中断，但进程未退出。
3. USB 设备掉线，驱动未退出。
4. 相机固件挂起。

**上述四种情形中进程均未退出，`Restart=on-failure` 永不触发。这是本章要解决的核心问题。**

### 5.2 三层防护机制

对"进程存活但无数据"的故障，防护可分为三层，见表 21-5；第 1 层由 *Restart* 策略提供，第 2 层由 *service* 自身的 *sd_notify* 心跳提供，第 3 层需自行实现。

**表 21-5　三层故障防护机制**

| 层级 | 机制 | 检测对象 | 实现者 |
|---|---|---|---|
| 第 1 层 | `Restart=on-failure` | 进程退出 | *systemd* 内置 |
| 第 2 层 | `WatchdogSec=` 与 `sd_notify` | 进程主循环是否运转 | *systemd* 内置 |
| 第 3 层 | 应用层 *watchdog* | 业务数据流是否流动 | 需自行实现 |

brain 选取第 3 层，依据有两点：

1. 第 2 层只能检测"主循环卡住"，检测不到"循环仍在运转但无数据产出"。
2. 第 3 层可检查业务语义，例如是否出现新帧、时间戳是否推进。

**因此第 3 层是唯一能覆盖"进程存活、数据停滞"的机制，也是本章后续实现的方案。**

### 5.3 brain 的应用层 *watchdog*

brain 的实现文件为 `camera_watchdog.py`（138 行），核心代码见下。

```python
STARTUP_GRACE_SEC = 45 # 启动宽限 45 秒（相机启动慢）
STALL_TIMEOUT_SEC = 5 # 数据停滞 5 秒 → 判定卡死

class CameraWatchdog(Node):
    def __init__(self):
        # 订阅 CameraInfo 而不是 Image！
        # 订阅 Image 每秒要复制 640x480@30 = 27.6 MB/s 的 Python 内存，
        # 看门狗自己的负载会把图像话题拖慢，然后自己报警 —— 死循环
        self.create_subscription(CameraInfo, "/camera/color/camera_info", ...)

    def record_frame(self, stream, msg):
        now = time.monotonic() # 单调时钟
        self.last_frame[stream] = now
        stamp = msg.header.stamp.sec * 1e9 + msg.header.stamp.nanosec
        # 要求时间戳【严格递增】：重复帧/乱序帧不能刷新计时器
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
        # 第 3 层：收到了但时间戳不推进（僵尸帧）
        if now - last_stamp_progress > STALL_TIMEOUT_SEC:
            failed.append("timestamp_stalled")
        # 自杀（非零退出码）
        os._exit(20)
```

三个设计要点归纳于表 21-6。

**表 21-6　应用层看门狗的三个设计要点**

| 序号 | 设计 | 理由 |
|---|---|---|
| ① | 订阅 `CameraInfo` 而非 `Image` | 带宽降低约 99%，*watchdog* 不拖慢系统 |
| ② | 要求 `header.stamp` 严格递增 | 防止僵尸帧（DDS 重复投递旧帧，表现为数据仍在更新） |
| ③ | 以 `os._exit(20)` 退出 | 非零退出码才能触发 `Restart=on-failure` |

**三项设计分别针对开销、误判与联动：只读 `CameraInfo` 使开销可忽略，时间戳严格递增排除伪活动，非零退出码把判定结果交由 *systemd* 处置。**

> 注：`os._exit()` 绕过解释器的清理流程，此处是有意为之——卡死的进程若走正常退出路径，可能被未完成的析构逻辑阻塞。

### 5.4 监督者脚本与 `wait -n`

**若 *watchdog* 退出后只重启 *watchdog*，卡死的相机进程仍留在原地，因此重启单位必须是整个相机栈。** brain 以单个脚本同时托管相机与 *watchdog*，用 `wait -n` 等待任一方先退出。

```bash
# ① 启动相机
ros2 launch mini_camera_real realsense_monitor.launch.py ... &
CAMERA_PID=$!

# ② 启动看门狗
python3 camera_watchdog.py &
WATCHDOG_PID=$!

# 等【任意一个】退出
set +e
wait -n "$CAMERA_PID" "$WATCHDOG_PID"
FIRST_STATUS=$?
set -e

# ③ 判断谁退的
if ! kill -0 "$CAMERA_PID" 2>/dev/null; then
    CAMERA_STATUS=$FIRST_STATUS
    # 相机服务应常驻：即使"正常退出"也强制重启
    [ "$CAMERA_STATUS" -ne 0 ] || CAMERA_STATUS=21
    exit "$CAMERA_STATUS"
fi
exit "$FIRST_STATUS" # 看门狗退的，透传退出码
```

该设计的因果链为：

1. *watchdog* 判定数据停滞，调用 `os._exit(20)`。
2. `wait -n` 返回 20。
3. 监督者脚本以 20 退出。
4. *systemd* 依 `Restart=on-failure` 重启整个服务。
5. 相机、监控与 *watchdog* 被一并重新拉起。

**"整个服务"是关键：重启的作用单位是 *unit*，而非其中的单个进程。**

### 5.5 三级关闭与进程组终止

**卡死的进程不响应 `SIGINT` / `SIGTERM`，因此关闭流程必须分级，并最终作用于进程组。**

```bash
shutdown_all() {
    # 第 1 级：SIGINT（优雅）
    kill -INT "$CAMERA_PID"
    等 5 秒

    # 第 2 级：SIGTERM
    kill -TERM "$CAMERA_PID"
    等 2 秒

    # 第 3 级： SIGKILL【整个进程组】
    kill -KILL -"$CAMERA_PID" # 负号 = 进程组
}
```

进程组结构与信号投递范围见图 21-4。

**图 21-4　进程组结构与信号投递范围**

```
supervisor → ros2 launch → realsense2_camera_node
                             ↑
                      被 SIGSTOP 冻住
```

若只终止 `ros2 launch`：

1. `ros2 launch` 收不到子进程退出事件，卡在等待状态。
2. 形成死锁（实测卡死 30 秒以上）。
3. 以 `kill -KILL -$PGID` 终止整个进程组，全部进程一并退出。

**前提是启动时以 `set -m` 使后台任务获得独立进程组；否则负号形式的进程组终止会命中错误的进程集合。**

> 注意：进程组终止的负号不可省略，`kill -KILL "$PID"` 只作用于单个进程，无法清理冻死的子进程。

### 5.6 单实例保护

**USB 相机为独占设备，两个相机进程并存会导致双方都只能获得残缺数据。** 其故障链为：

1. USB 设备为独占资源。
2. 两个 `realsense2_camera_node` 争用 `/dev/video0`。
3. 双方均只能获得残缺数据（实测帧率由 30 Hz 降至 1.5 Hz）。
4. *watchdog* 判定数据停滞。
5. 服务进入无限重启。

两道防线分别针对脚本层与进程层：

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
    exit 0 # 用 0 不用 1，避免 systemd 重启风暴
fi
```

两种退出码的后果差异见表 21-7。

**表 21-7　单实例冲突时的退出码语义**

| 退出码 | *systemd* 判定 | 后续行为 |
|---|---|---|
| `exit 1` | failed | `Restart=on-failure` 触发重启，再次冲突，形成重启风暴 |
| `exit 0` | success | 不重启，服务转入 `inactive`，安静停止 |

**单实例冲突不属于"需要重试的故障"，而属于"不应启动的环境条件"，因此以 0 退出是正确语义。**

> 注：`exit 0` 之后服务处于 `inactive`，运维侧须依靠 *unit* 之外的告警手段发现该情形，不能期待 `Restart` 兜底。

### 5.7 重启风暴的兜底限制

**即使退出码语义正确，周期性重启仍会持续消耗 CPU 并淹没日志。** *unit* 层以 `StartLimit` 限制重启频次：

```ini
[Unit]
# 5 分钟内最多重启 10 次
StartLimitIntervalSec=300
StartLimitBurst=10
```

**缺少该限制时，相机不在位的情况下 *watchdog* 会无限触发重启（实测 88 次，持续占用 CPU 并写满日志）。**

超过限制后服务保持失败状态，需手动恢复：

```bash
sudo systemctl reset-failed mini-realsense
sudo systemctl start mini-realsense
```

> 注意：`StartLimitBurst` 被触发后不会自动解除，必须执行 `reset-failed` 才能重新进入可启动状态。

### 5.8 实测：完整闭环

**测试方法：以 `SIGSTOP` 冻结相机进程，构造"进程存活但不工作"的故障。**

```bash
CAM=$(pgrep -f '[r]ealsense2_camera_node' | head -1)
kill -STOP $CAM # 冻住，不是杀死
```

**实测日志：**

```
14:41:21 [CRITICAL] 相机数据流停滞: color=5.5s; frame_count=1882; 请求 systemd 重启
14:41:21 [camera-supervisor] 看门狗请求重启，status=20
14:41:26 [camera-supervisor] launch 忽略 SIGINT，改发 SIGTERM
14:41:26 systemd: Main process exited, code=exited, status=20/n/a
14:41:26 systemd: Failed with result 'exit-code'
14:41:31 systemd: Scheduled restart job, restart counter is at 1
14:41:31 systemd: Started ...（新实例）
```

实测指标见表 21-8。

**表 21-8　完整闭环的实测指标**

| 指标 | 值 |
|---|---|
| 检测延迟 | 5.5 秒（`STALL_TIMEOUT_SEC`） |
| 关闭耗时 | 5 秒（三级关闭） |
| 重启等待 | 5 秒（`RestartSec`） |
| 总恢复时间 | 约 10 秒 |
| MainPID | 8937 → 9204（新实例） |
| NRestarts | 0 → 1 |
| 相机恢复帧率 | 29.98 Hz |

两类防护方案的效果对比见表 21-9。

**表 21-9　两种防护方案的效果对比**

| 故障类型 | `Restart=on-failure` 单独 | 叠加应用层 *watchdog* |
|---|---|---|
| 进程崩溃 | 是（`RestartSec` 后重启） | 是 |
| 进程卡死 | 否（永不触发） | 是（5 秒发现，10 秒恢复） |
| 僵尸帧（时间戳不推进） | 否 | 是 |

**总恢复时间约 10 秒。三段延时分别由 `STALL_TIMEOUT_SEC`、三级关闭的等待时长与 `RestartSec` 控制，可独立调整。**

### 5.9 完整服务文件

最终部署的 *unit* 文件如下，其中 `StartLimit` 与 `KillSignal` 两项是前几节结论的直接体现。

```ini
[Unit]
Description=Mini Robot RealSense D435i Camera (supervisor + watchdog)
After=network-online.target
Wants=network-online.target
# 防重启风暴
StartLimitIntervalSec=300
StartLimitBurst=10

[Service]
Type=simple
User=ubuntu
Group=ubuntu
# 相机需要 video 组
SupplementaryGroups=video
Environment=HOME=/home/ubuntu
# 指向监督者脚本（不是直接指向相机）
ExecStart=/home/ubuntu/mini_robot/50_scripts/bringup/start_realsense.sh

# 崩溃/卡死自动重启
Restart=on-failure
RestartSec=5

# 优雅关闭
KillMode=mixed
KillSignal=SIGINT
TimeoutStopSec=20

StandardOutput=journal
StandardError=journal

[Install]
WantedBy=multi-user.target
```

**`ExecStart` 指向监督者脚本，而非 `ros2 launch`，这是控制权的分层：**

**图 21-5　`ExecStart` 的层次结构**

```
.service → start_realsense.sh（监督者）
              ├── ros2 launch ...（相机 + 监控）
              └── camera_watchdog.py（看门狗）
```

**监督者脚本是唯一被 *systemd* 直接管理的进程；相机与 *watchdog* 对它而言是子进程，因此任一方的异常都能被统一转换为该脚本的退出码。**

> 注：`TimeoutStopSec=20` 用于容纳三级关闭的累计等待（5 秒 + 2 秒 + 强杀），设置过短会导致 *systemd* 提前发送 `SIGKILL`，绕过优雅关闭。

### 5.10 文件布局与归属判据

**代码归属由"是否需要编译"与"由谁调用"两条判据决定。** 工程目录结构见图 21-6。

**图 21-6　工程目录结构**

```
50_scripts/
├── build_ws.sh 构建脚本
└── bringup/ 启动相关（学 brain 的分目录）
    ├── start_camera.sh 假相机（第21章原服务）
    ├── start_realsense.sh 真相机（监督者）
    └── camera_watchdog.py 看门狗

60_services/
├── mini-camera.service 假相机服务
└── mini-realsense.service 真相机服务
```

归属判据见表 21-10。

**表 21-10　代码归属判据**

| 代码形态 | 存放位置 |
|---|---|
| 可由 `ros2 run` 调用 | `30_ros_ws/src/`（需编译） |
| 只能由 `bash` / `python3` 运行 | `50_scripts/bringup/`（不编译） |
| 被 *systemd* 引用的 `.service` | `60_services/` |

**判据的实质是构建期与运行期的分离：需要编译的进入工作空间，纯脚本进入 `50_scripts/`，*unit* 文件单独集中管理。**

---

## 六、练习

**练习分为自测题与动手题两段，前者对应本章各节的判据，后者对应可观测的实测现象。**

### 6.1 自测题

**① 简答**：为什么不直接在 `ExecStart` 中写 `ros2 run ...`，而要通过脚本调用？

<details><summary>答案</summary>

1. *systemd* 的 `ExecStart` 只能写一行，而启动逻辑可能很长（加载环境、管理多进程）。
2. 脚本能实现优雅关闭（`trap` 信号，`SIGINT` → `SIGTERM` → `SIGKILL` 分级），*unit* 配置无法表达。
3. 脚本可复用：手动运行、*systemd* 托管与 CI 执行共用同一份实现。

</details>

**② 简答**：`SupplementaryGroups=video` 的作用是什么？

<details><summary>答案</summary>

为服务进程补充 `video` 组权限，使以普通用户（`User=ubuntu`）运行的服务也能访问 `/dev/video*` 设备。这是"不以 *root* 访问硬件"的标准做法，与第 06 章的 *udev* 规则配套。

</details>

**③ 简答**：`Restart=on-failure` 与 `Restart=always` 有何区别？

<details><summary>答案</summary>

- `on-failure`：仅在非零退出码时重启，正常停止不重启。
- `always`：无论退出码如何都重启；但 `systemctl stop` 会阻止重启。

相机服务采用 `on-failure`，因为正常 stop 不应导致重新拉起。

</details>

**④ 简答**：`KillMode=mixed` 中的 "mixed" 指什么？

<details><summary>答案</summary>

停止服务时：主进程收到 `KillSignal`（此处为 `SIGINT`），有机会优雅退出；子进程收到 `SIGKILL`，被直接终止。该组合使主进程得以清理资源，同时避免子进程成为孤儿。

</details>

**⑤ 简答**：`Restart=on-failure` 为什么发现不了"进程卡死"？

<details><summary>答案</summary>

`Restart=on-failure` 只监视进程退出事件（退出码或信号）。若进程仍存活，*systemd* 即认为其健康，永不触发重启。卡死、死锁、DDS 断连、USB 掉线等情形下进程均未退出，因此必须依赖应用层 *watchdog*。

</details>

**⑥ 简答**：为什么 *watchdog* 要求 `header.stamp` 严格递增，而不是"收到消息即视为存活"？

<details><summary>答案</summary>

DDS 可能重复投递旧帧（RELIABLE QoS 的重传或缓存回放）。若"收到即视为存活"，僵尸帧会令 *watchdog* 误判系统正常；只有时间戳严格递增，才能证明相机确实在产出新帧，而非重复旧数据。

</details>

**⑦ 简答**：单实例保护为什么用 `exit 0` 而不是 `exit 1`？

<details><summary>答案</summary>

`exit 1` 使 *systemd* 判定失败，`Restart=on-failure` 触发重启，再次冲突、再次失败，形成重启风暴。`exit 0` 使 *systemd* 判定正常退出，不重启，服务转入 `inactive`。单实例冲突不是"需要重试的故障"，而是"不该启动的环境条件"，因此应当安静退出。

</details>

### 6.2 动手题

**①** 将 `mini-camera.service` 改为 `Restart=always`，观察行为差异。

<details><summary>提示</summary>

```bash
sudo sed -i 's/Restart=on-failure/Restart=always/' /etc/systemd/system/mini-camera.service
sudo systemctl daemon-reload
sudo systemctl restart mini-camera
# 然后 systemctl stop，观察是否又自动起来（应该不会，stop 会阻止）
```

</details>

**②** 增加依赖声明：使服务在 ROS 环境就绪后才启动。

<details><summary>提示</summary>

```ini
[Unit]
After=network-online.target
Wants=network-online.target
# 如果依赖别的服务：
# After=mini-config.service
# Wants=mini-config.service
```

</details>

**③** 将 *watchdog* 的 `STALL_TIMEOUT_SEC` 改为 2 秒，再以 `kill -STOP` 冻结相机，测量重启耗时。

<details><summary>提示</summary>

```bash
MINI_CAMERA_STALL_TIMEOUT_SEC=2 sudo systemctl restart mini-realsense
CAM=$(pgrep -f '[r]ealsense2_camera_node' | head -1)
kill -STOP $CAM
```

观察 *journalctl* 中从 STOP 到 restart 的秒数。注意：改环境变量要在 *service* 中设 `Environment=`，不能在命令行临时指定。

</details>

**④** 为 *watchdog* 增加深度流检查（`MINI_CAMERA_WATCH_STREAMS=color,depth`），然后关闭深度流，观察其报错内容。

<details><summary>提示</summary>

```bash
# realsense.yaml 里 enable_depth: true
# 然后 script 会自动设 MINI_CAMERA_WATCH_STREAMS=color,depth
```

若只开彩色流却监视 depth，*watchdog* 会报 `depth=never` 并退出。这说明**监视清单必须与实际启用的流一致**。

</details>

---

## 七、小结

**本章的内容不止于编写一个 *service* 文件，而是构建三项相互补充的防护，见表 21-11。**

**表 21-11　三项防护机制与实测结果**

| 机制 | 检测对象 | 实测 |
|---|---|---|
| `Restart=on-failure` | 进程退出 | 实验 21.2 |
| 应用层 *watchdog* | 数据流停滞 | 第 5.8 节，5.5 秒发现 |
| `StartLimit` | 重启风暴 | 88 次 → 10 次上限 |

**核心结论：`Restart=on-failure` 只能保证"进程在运行"，*watchdog* 才能保证"系统真正在工作"；而"进程在运行、系统未工作"恰恰是机器人系统最常见的故障形态。**

**配套文件（均位于 `50_scripts/bringup/`）：**

```
start_realsense.sh 监督者：相机 + 看门狗 + wait -n + 三级关闭 + 单实例保护
camera_watchdog.py 看门狗：数据停滞检测 + 时间戳推进检查
```

**要点归纳：**

1. *systemd* 把"人工值守"转变为"系统托管"：开机自启、崩溃重启、日志持久化。
2. 8 个关键配置：`After` / `Type` / `User` / `SupplementaryGroups` / `Environment` / `ExecStart` / `Restart` / `RestartSec`。
3. `ExecStart` 指向脚本——*unit* 文件容纳不下复杂启动逻辑。
4. `SupplementaryGroups=video`——不以 *root* 访问相机设备。
5. `KillSignal=SIGINT`——使脚本走完完整的优雅关闭流程。
6. `KillMode=mixed`——主进程优雅退出，子进程强制回收。
7. 实测自动重启：`kill -9` 后 5 秒重启，`NRestarts` 增 1。
8. brain 共 19 个服务，遵循同一模式；由 `deploy_services.py` 按机器 profile 部署。
