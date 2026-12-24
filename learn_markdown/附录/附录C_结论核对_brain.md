# 附录 C 结论核对：VM 实操 vs brain 真实工程

> ⭐ 本附录把前面各章的**实测结论**逐条拿到 brain 源码里验证。
> 目的：找出实操环境中可能得出的**错误或不精确的结论**。

---

## 核对汇总表

| 章 | 结论 | brain 证据 | 判定 |
|---|---|---|---|
| 04 | Python rclpy 做不到 1kHz | ⭐ `m8229_node.cpp`: "Publishing at 1 kHz from a ROS timer is best-effort" | ✅ 完全印证 |
| 04 | 「1kHz 控制环」 | ⚠️ 实际 **1kHz EtherCAT 循环 + 100Hz ROS 发布**（两层） | 🔶 需精确化 |
| 05 | Python vs C++ 抖动差 10% | 🔶 无直接对比数据，但"实时与 ROS 解耦"间接支持 | 🔶 间接 |
| 06 | `/dev/video*` 属 video 组 | ✅ udev 规则 | ✅ |
| 06 | GMSL2 相机需预配置 | ✅ brain 用 GMSL2，非 USB 热插拔 | ✅ |
| 07 | 雷达 UDP `56100~56500` | ✅ `MID360_config.json` 完全不差 | ✅ |
| 07 | ROS 2 DDS = UDP socket | ✅ | ✅ |
| 08 | core dump 用 apport | ⚠️ **brain 无任何 core dump 配置** | ⚠️ brain 短板 |
| 08 | 可复现的崩溃分析 | ✅ 我们造的 BrokenPipeError 案例 | ✅ |
| 09 | 雷达用 BEST_EFFORT | ⭐⭐ `converter.cpp` **中文注释直接印证** | ✅ 完美 |
| 09 | 相机 RELIABLE | ✅ 所有 yaml `"default"`，项目无覆盖 | ✅ |
| 09 | `/tf_static` 用 `transient_local` | ✅ brain 里 12+ 处 `TRANSIENT_LOCAL` | ✅ |
| 10 | `cancel_callback` 默认 REJECT | ✅ brain 显式传 `ACCEPT` | ✅（本章已修正） |

---

## ⭐⭐⭐ 印证 1：1kHz 的真相（`m8229_node.cpp` 文件头）

**brain 作者自己写的设计说明（原文）：**

```cpp
// m8229_node.cpp
// Architecture:
//   * A dedicated SCHED_FIFO real-time thread runs the EtherCAT cyclic task at
//     1 kHz (1 ms period) using clock_nanosleep(TIMER_ABSTIME). This is the
//     loop that actually talks to the bus - it must not be blocked by ROS.
//   * The RT thread owns a fixed-size six-axis pipeline: filtering, fixed
//     wrench transform, CoP, numeric risk state, and continuity counters. It
//     publishes one complete state through a lock-free latest-value buffer.
//   * A separate fixed-size SPSC queue preserves the independent weight path.
//   * Normal ROS timers (driven by the executor) read the latest sample and
//     publish:
//         /force_sensor/wrench   @ ~1 kHz
//         /force_sensor/weight   @ 1 Hz
//
// Publishing at 1 kHz from a ROS timer is best-effort; the authoritative 1 kHz
// timing is the EtherCAT loop. If you need every single sample delivered
// downstream without loss, prefer EtherCAT-side logging or a larger PDO that
// batches samples. For control/monitoring at 1 kHz this design is standard.
```

### 这验证了什么

| 我们第 04 章的实测 | brain 的说明 |
|---|---|
| Python 1kHz 定时器实测只有 867 Hz | ⭐ **"Publishing at 1 kHz from a ROS timer is best-effort"** |
| 1kHz 必须 C++ | ✅ C++ + `clock_nanosleep(TIMER_ABSTIME)` |
| 需要 RT 调度 | ✅ **独立 SCHED_FIFO 实时线程** |

### 这修正了什么

**我们之前说「brain 的 1kHz 控制环」—— 不精确。实际是：**

```
① 独立 SCHED_FIFO 实时线程
     → 1kHz EtherCAT 循环（clock_nanosleep 绝对时间）
     → 写 lock-free 最新值缓冲
     → ⭐ 这个循环"不能被打断"（must not be blocked by ROS）

② 普通 ROS timer（executor 驱动）
     → 读最新值 → 发布到话题
     → ⭐ realtime_publish_rate_hz 默认 = 100.0（不是 1000！）
```

**源码证据：**
```cpp
// m8229_node.cpp L256
realtime_publish_rate_hz_ = declare_parameter<double>("realtime_publish_rate_hz", 100.0);
//                                              ⭐ 默认 100 Hz
```

**⭐⭐⭐ 核心设计模式：**
> **实时任务（RT 线程）和 ROS 通信（executor timer）必须解耦。
> RT 线程只管硬件时序，ROS timer 只负责"把最新值发出去"。
> ROS 发布是 best-effort，硬实时在 RT 线程里保证。**

---

## ⭐⭐ 印证 2：雷达 QoS 的中文注释（`converter.cpp`）

**brain 源码：**
```cpp
// converter.cpp:34-35
// Reliable 模式在订阅端处理稍慢时积压旧帧，拖低实时接收频率。
const auto sensor_qos = rclcpp::SensorDataQoS().keep_last(5);
```

**⭐⭐⭐ 这和我们第 09 章的结论**一字不差**：**

| 我们第 09 章 | brain 注释 |
|---|---|
| UDP + BEST_EFFORT 是因为"丢一两帧无所谓，但不要重传延迟" | **"Reliable 模式在订阅端处理稍慢时积压旧帧，拖低实时接收频率"** |

**⭐ 同一个道理，两种表达。**

### 顺带印证：看门狗的 QoS

```cpp
// lidar_watchdog.cpp:82
const auto qos = rclcpp::SensorDataQoS().keep_last(1);
//                                                        ⭐ 只要最新 1 帧！
```

**⭐⭐ 看门狗只需要"最新一帧"，不需要历史 → `depth=1` 最省资源。**
**（这就是第 03 章讲的看门狗设计的最佳实践）**

---

## ⚠️ 修正：brain 没有配置 core dump

**我们第 08 章说「Ubuntu 用 apport，core 存 `/var/crash/`」—— 这是**Ubuntu 的默认行为**，没错。**

**但在 brain 工程里搜不到任何：**
```
core_pattern
coredumpctl
ulimit -c
LimitCore
```

**⭐⭐ 这意味着：**
```
brain 的进程崩溃
    ↓
可能连 core 都没有保存
    ↓
⭐ 这是 brain 的一个**潜在短板**（不是我们的结论错，而是 brain 没做）
```

**⭐ 建议（如果要在 brain 上做崩溃分析）：**
```bash
# ① 开启 core dump（systemd 服务里）
[Service]
LimitCore=infinity

# ② 或用 systemd-coredump
systemctl status systemd-coredump
coredumpctl list
```

---

## ⭐ 新知识：brain 的 3 个设计模式

### ① 实时与 ROS 解耦（上文已述）

### ② 看门狗用 `keep_last(1)`

```cpp
const auto qos = rclcpp::SensorDataQoS().keep_last(1);
```

**⭐ 只要最新帧，避免积压。**

### ③ brain 的 Python 代码没有 >50Hz 的定时器

**实测搜索结果：搜 `create_timer(1.0 / 50~199)` 在所有 `.py` 文件里 —— **零命中**。**

**⭐⭐ 印证了「高频任务都在 C++ 里」这个结论。**

---

## 📊 结论：我们的实操结论可靠吗

| 判定 | 数量 | 说明 |
|---|---|---|
| ✅ **完全印证** | 8 条 | 设备/网络/QoS/动作/1kHz 限制 |
| 🔶 **需精确化** | 2 条 | 「1kHz 控制环」→ 两层架构；抖动 10% 间接支持 |
| ⚠️ **brain 的短板** | 1 条 | 没配 core dump |

**⭐⭐ 总体：VM 上做的实操结论**是可靠的**，因为它们都是从源码/实测直接得出的，
不依赖具体硬件。**例外是"抖动绝对值"，因为 VM 环境（虚拟化、非 RT 内核）
和 Jetson（RT 内核、真实硬件）差异大。**

**⭐ 最重要的一课：**
> **在 VM 里能验证的：机制、接口、协议、API 行为、QoS 规则、源码逻辑。**
> **在 VM 里验证不了的：绝对性能数字（抖动、延迟、带宽）——
> 这些必须上真机测。**