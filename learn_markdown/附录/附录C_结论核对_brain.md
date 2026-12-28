# 附录 C 结论核对：虚拟机实操与 brain 真实工程

> 本附录将前述各章的实测结论逐条与 brain 源码比对。
> 目的：识别在虚拟机实操环境中可能得出的错误或不精确结论。

---

## 一、核对汇总

核对结果汇总见表 C-1。

**表 C-1　结论核对汇总**

| 章 | 结论 | brain 证据 | 判定 |
|---|---|---|---|
| 04 | Python *rclpy* 无法支撑 1 kHz | `m8229_node.cpp`："Publishing at 1 kHz from a ROS timer is best-effort" | 完全印证 |
| 04 | "1 kHz 控制环" | 实为 1 kHz EtherCAT 循环 + 100 Hz ROS 发布（两层） | 需精确化 |
| 05 | Python 与 C++ 抖动相差约 10% | 无直接对比数据，但"实时与 ROS 解耦"间接支持 | 间接支持 |
| 06 | `/dev/video*` 属 `video` 组 | *udev* 规则 | 是 |
| 06 | GMSL2 相机需预配置 | brain 使用 GMSL2，非 USB 热插拔 | 是 |
| 07 | 雷达 UDP 端口 `56100~56500` | `MID360_config.json` 完全一致 | 是 |
| 07 | ROS 2 DDS 底层为 UDP *socket* | 是 | 是 |
| 08 | *core dump* 由 *apport* 处理 | brain 无任何 *core dump* 配置 | brain 短板 |
| 08 | 崩溃分析可复现 | 自建的 *BrokenPipeError* 案例 | 是 |
| 09 | 雷达使用 `BEST_EFFORT` | `converter.cpp` 中文注释直接印证 | 完全印证 |
| 09 | 相机使用 `RELIABLE` | 各 yaml 均为 `"default"`，项目未覆盖 | 是 |
| 09 | `/tf_static` 使用 `transient_local` | brain 中 12 处以上 `TRANSIENT_LOCAL` | 是 |
| 10 | `cancel_callback` 默认返回 `REJECT` | brain 显式传 `ACCEPT` | 本章已修正 |

---

## 二、印证：1 kHz 的真实结构

`m8229_node.cpp` 文件头的设计说明（原文）：

```cpp
// m8229_node.cpp
// Architecture:
// * A dedicated SCHED_FIFO real-time thread runs the EtherCAT cyclic task at
// 1 kHz (1 ms period) using clock_nanosleep(TIMER_ABSTIME). This is the
// loop that actually talks to the bus - it must not be blocked by ROS.
// * The RT thread owns a fixed-size six-axis pipeline: filtering, fixed
// wrench transform, CoP, numeric risk state, and continuity counters. It
// publishes one complete state through a lock-free latest-value buffer.
// * A separate fixed-size SPSC queue preserves the independent weight path.
// * Normal ROS timers (driven by the executor) read the latest sample and
// publish:
// /force_sensor/wrench @ ~1 kHz
// /force_sensor/weight @ 1 Hz
//
// Publishing at 1 kHz from a ROS timer is best-effort; the authoritative 1 kHz
// timing is the EtherCAT loop. If you need every single sample delivered
// downstream without loss, prefer EtherCAT-side logging or a larger PDO that
// batches samples. For control/monitoring at 1 kHz this design is standard.
```

### 印证内容

第 04 章的实测与 brain 的设计说明对应关系见表 C-2。

**表 C-2　第 04 章实测与 brain 设计说明的对应**

| 第 04 章实测 | brain 的设计说明 |
|---|---|
| Python 1 kHz 定时器实测仅 867 Hz | "Publishing at 1 kHz from a ROS timer is best-effort" |
| 1 kHz 须使用 C++ | C++ + `clock_nanosleep(TIMER_ABSTIME)` |
| 需要 RT 调度 | 独立 `SCHED_FIFO` 实时线程 |

### 需要修正之处

前述"brain 的 1 kHz 控制环"表述不精确。实际结构为两层：

```
① 独立 SCHED_FIFO 实时线程
   → 1 kHz EtherCAT 循环（clock_nanosleep 绝对时间）
   → 写入 lock-free 最新值缓冲
   → 该循环不得被 ROS 阻塞

② 普通 ROS timer（executor 驱动）
   → 读取最新值并发布话题
   → realtime_publish_rate_hz 默认 100.0（非 1000）
```

源码依据：

```cpp
// m8229_node.cpp L256
realtime_publish_rate_hz_ = declare_parameter<double>("realtime_publish_rate_hz", 100.0);
// 默认 100 Hz
```

**核心设计模式：实时任务（RT 线程）与 ROS 通信（executor timer）必须解耦。RT 线程只负责硬件时序，ROS timer 只负责将最新值发出。ROS 发布为 best-effort，硬实时由 RT 线程保证。**

---

## 三、印证：雷达 QoS 的中文注释

`converter.cpp` 源码：

```cpp
// converter.cpp:34-35
// Reliable 模式在订阅端处理稍慢时积压旧帧，拖低实时接收频率。
const auto sensor_qos = rclcpp::SensorDataQoS().keep_last(5);
```

与第 09 章结论的对应关系见表 C-3。

**表 C-3　第 09 章结论与 brain 注释的对应**

| 第 09 章结论 | brain 注释 |
|---|---|
| UDP + `BEST_EFFORT` 的原因：丢帧可容忍，重传带来的延迟不可接受 | "Reliable 模式在订阅端处理稍慢时积压旧帧，拖低实时接收频率" |

同一原理的两种表述。

### 顺带印证：看门狗的 QoS

```cpp
// lidar_watchdog.cpp:82
const auto qos = rclcpp::SensorDataQoS().keep_last(1);
// 仅保留最新 1 帧
```

**看门狗仅需最新一帧，无需历史数据，因此 `depth=1` 最为节省资源。** 这与第 03 章阐述的看门狗设计原则一致。

---

## 四、修正：brain 未配置 core dump

第 08 章指出"Ubuntu 使用 *apport*，*core* 文件存于 `/var/crash/`"，这是 Ubuntu 的默认行为，结论本身无误。

但在 brain 工程中检索不到以下任何一项：

```
core_pattern
coredumpctl
ulimit -c
LimitCore
```

其含义是：

```
brain 的进程崩溃时可能不保存 core 文件
→ 这是 brain 的潜在短板（非本章结论有误，而是 brain 未配置）
```

若需在 brain 上进行崩溃分析，可采取：

```bash
# ① 在 systemd 服务中开启 core dump
[Service]
LimitCore=infinity

# ② 或使用 systemd-coredump
systemctl status systemd-coredump
coredumpctl list
```

---

## 五、brain 的三个设计模式

### 5.1 实时与 ROS 解耦

见第二节。

### 5.2 看门狗使用 `keep_last(1)`

```cpp
const auto qos = rclcpp::SensorDataQoS().keep_last(1);
```

仅保留最新帧，避免队列积压。

### 5.3 brain 的 Python 代码无高于 50 Hz 的定时器

对全部 `.py` 文件检索 `create_timer(1.0 / 50~199)`，结果为零命中。

**这印证了"高频任务均在 C++ 中实现"这一结论。**

---

## 六、结论可靠性评估

**表 C-4　结论判定分布**

| 判定 | 数量 | 说明 |
|---|---|---|
| 完全印证 | 8 条 | 设备、网络、QoS、动作、1 kHz 限制 |
| 需精确化 | 2 条 | "1 kHz 控制环" → 两层架构；抖动 10% 为间接支持 |
| brain 的短板 | 1 条 | 未配置 *core dump* |

**虚拟机上的实操结论总体可靠**，因其均由源码与实测直接得出，不依赖具体硬件。例外是抖动绝对值：虚拟机环境（虚拟化、非 RT 内核）与 Jetson（RT 内核、真实硬件）差异显著。

> 注：本附录的核对基准为 brain 工程源码的当前版本。若上游依赖升级（如 Orbbec SDK 或内核版本变更），部分结论需重新核对。

**最重要的结论：**

> 在虚拟机中可以验证的是机制、接口、协议、API 行为、QoS 规则与源码逻辑。
> 在虚拟机中无法验证的是绝对性能数字（抖动、延迟、带宽），此类指标必须在真实硬件上测量。
