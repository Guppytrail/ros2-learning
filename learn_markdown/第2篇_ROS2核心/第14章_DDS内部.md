# 第 14 章 DDS 内部

> 篇：第 2 篇 ROS 2 核心｜前置：第 07 章（网络与 IPC）、第 09 章（QoS）
> brain 对应：`m8229_force_sensor/config/fastdds_udp.xml`（为单个驱动单独配 transport）、
> 域隔离（相机链 10、调试 42）、RMW 实现选择

---

## 一、学习目标

- [ ] 说清 RMW 在 ROS 2 里的位置，以及"换 RMW"意味着换什么
- [ ] 区分 Domain / Participant / Endpoint / Topic / QoS 五个概念
- [ ] 能从端口占用反推 participant 数量
- [ ] 说清 DDS 的发现过程，以及为什么"同一台机器通、跨机不通"
- [ ] 能按清单诊断跨机通信失败
- [ ] 理解为什么真实工程要给某个驱动单独配 transport

---

## 二、概念

### 2.1 RMW 在 ROS 2 里的位置

ROS 2 不直接把 DDS 接口暴露给用户，中间隔了一层 **RMW**（ROS Middleware）：

```
用户代码        rclpy / rclcpp
                    ↓
抽象层          rcl  （Node / Publisher / Subscription / QoS）
                    ↓
中间件适配      RMW  （rmw_fastrtps_cpp / rmw_cyclonedds_cpp / ...）
                    ↓
DDS 实现        Fast DDS / Cyclone DDS / Connext ...
                    ↓
传输层          UDP（组播 + 单播） 或 共享内存
```

**换 RMW 意味着换整套发现协议与传输实现**，但 RMW 之上的 ROS 概念（话题、QoS、图）不变。

本工程实测的默认 RMW：

```text
rmw_fastrtps_cpp
```

查看方式：

```python
from rclpy.utilities import get_rmw_implementation_identifier
print(get_rmw_implementation_identifier())
```

**为什么要关心 RMW？** 因为发现行为、端口分配、跨机能力都由它决定。
Cyclone DDS 与 Fast DDS 在组播策略、默认端口、共享内存使用上都有差异。

### 2.2 五个概念

**表 14-1　DDS 的五个核心概念**

| 概念 | 是什么 | ROS 2 里的对应 |
|---|---|---|
| **Domain** | 一个逻辑隔离域，用整数标识 | `ROS_DOMAIN_ID` |
| **Participant** | 一个加入域的实体，占端口、参与发现 | **每个 ROS 节点一个**（默认） |
| **Endpoint** | participant 上的收/发端点 | Publisher / Subscription |
| **Topic** | 端点之间匹配的话题名 + 类型 | `create_publisher` 的第一个参数 |
| **QoS** | 传输契约 | 第 09 章 |

**关键：参与者是"节点级"的，不是"进程级"的。**
一个进程里 `rclpy.init()` 一次、创建三个 Node，就是三个 participant。

### 2.3 端口分配公式

**这不是 ROS 定的，是 DDS 规范定的：**

```
discovery 组播端口   = 7400 + 250 × domain
discovery 单播端口   = 7400 + 250 × domain + 1
user traffic 端口    = 7400 + 250 × domain + 10 + 2 × participantId
```

**本工程实测（domain = 42）：**

**表 14-2　域 42 的实际端口占用**

| 端口 | socket 数 | 用途 |
|---|---|---|
| `17900` | 4 | discovery 组播（多个 participant 共用） |
| `17910`–`17919` | 各 1 | user traffic，**每个 participant 一个** |

`17900 = 7400 + 250 × 42` —— **公式与实测完全一致。**

**推论：**

1. **一个域最多 120 个 participant**（250 个端口里从 +10 开始，步长 2）；
2. **域号冲突会导致端口冲突**，两台机器同一个域号不是"互相能看见"，而是"必须互相能看见"；
3. 端口从 17910 起、步长 2，所以**看端口就能数 participant**。

### 2.4 发现过程

**表 14-3　DDS 发现的两个阶段**

| 阶段 | 机制 | 目的 |
|---|---|---|
| **SPDP**（Participant Discovery） | 周期向组播地址发心跳 | 找到域里还有哪些 participant |
| **SEDP**（Endpoint Discovery） | 建立单播连接后交换端点信息 | 知道对方有哪些 topic、什么类型、什么 QoS |

**这解释了两件常见现象：**

1. **"启动了但看不到"** —— SPDP 还没跑完。本工程实测首次发现耗时 **0.478 s**。
2. **"跨机不通但本机通"** —— 组播被路由器拦了。**组播不跨路由器**（第 07 章实验已证）。

### 2.5 跨机失败的四个原因

**表 14-4　跨机通信失败诊断清单（按排查顺序）**

| # | 原因 | 怎么确认 |
|---|---|---|
| 1 | **域号不同** | `echo $ROS_DOMAIN_ID` 两边对比 |
| 2 | **组播被阻断** | 检查是否跨路由器 / 交换机是否开了 IGMP snooping |
| 3 | **`ROS_LOCALHOST_ONLY=1`** | `env \| grep LOCALHOST` |
| 4 | **RMW 不同** | `RMW_IMPLEMENTATION` 与 `get_rmw_implementation_identifier()` |

**第 1 条最容易忽略，而且症状最像"网络问题"。**

本工程实测：域 42 能看到 3 个节点，**域 43 一个也看不到**——

```text
域42: /camera/camera  /mini_camera_watchdog  /real_camera_monitor
域43: （空）
```

**两边都"正常"，就是不互相可见。** 因为端口段完全不重叠（17900 段 vs 18150 段），
彼此在物理上就收不到对方的发现包。

**第 3 条有个陷阱：**

```text
默认（ROS_LOCALHOST_ONLY=0）       Publisher 1, Subscription 1
ROS_LOCALHOST_ONLY=1              Publisher 1, Subscription 1
```

**在本机上测不出差别** —— 因为本机节点本来就走回环。
这条只有在跨机时才体现，**不能用本机测试来验证它有没有生效**。

### 2.6 RMW 的 per-driver 配置

Fast DDS 支持用 XML 定义 participant 的传输配置，通过 `FASTRTPS_DEFAULT_PROFILES_FILE` 指定。

**典型用途：把某个驱动的 DDS 流量限制到指定网卡 / 关闭内建传输。**

brain 就是这么做的（见 3.1）。

---

## 三、brain 工程对照

### 3.1 给力传感器单独配 transport

`brain` 的 `30_ros_ws/src/drivers/m8229_force_sensor/config/fastdds_udp.xml`（630 字节）：

```xml
<profiles>
  <transport_descriptors>
    <transport_descriptor>
      <transport_id>jibot_force_udp</transport_id>
      <type>UDPv4</type>
    </transport_descriptor>
  </transport_descriptors>
  <participant profile_name="jibot_force_participant" is_default_profile="true">
    <rtps>
      <userTransports>
        <transport_id>jibot_force_udp</transport_id>
      </userTransports>
      <useBuiltinTransports>false</useBuiltinTransports>
    </rtps>
  </participant>
</profiles>
```

**三行关键配置的含义：**

| 配置 | 含义 |
|---|---|
| 自定义 `UDPv4` transport | 用自己定义的传输描述符，而不是默认的 |
| `userTransports` 只列它 | **只允许用这一条传输** |
| `useBuiltinTransports=false` | **关掉 Fast DDS 内建的传输** |

**效果：这个驱动的 DDS 流量被完全限定在自定义 transport 上**，不会走默认的网卡选择逻辑。

**为什么值得这么做？** 三个现实原因：

1. **多网卡机器默认选错网卡** —— 机器人常有 `eth0`（内网交换机）、`wlan0`（办公网）、
   `ap0`（自带热点），DDS 可能绑到不该绑的那块；
2. **隔离大流量** —— 相机/雷达是 MB/s 级，力传感器是 KB/s 级，
   混在同一条传输上会被挤；
3. **可复现** —— 显式写死 transport，换机器时不会因为网卡顺序变化而行为不同。

### 3.2 域隔离

brain 的相机链在域 **10**，本工程调试用域 **42**。

**这不是"随便选的数字"**，而是：

```
域 10 → 端口 9900–10149
域 42 → 端口 17900–18149
```

**两段完全不重叠**，所以两套系统可以同时在同一台机器上跑而互不干扰。

> 注意：域号只是"逻辑隔离"，不是安全边界。同一个域里的任何 participant
> 都能看到全部话题——想限制可见性要靠 QoS 或 DDS 安全插件（DDS-Security），
> 那是另一层的东西。

---

## 四、实验

### 实验 14.1　域隔离与端口映射

**目的**：验证域号决定端口段，并确认域隔离的强度。

**① 确认当前域与端口**

```bash
source /opt/ros/humble/setup.bash
export ROS_DOMAIN_ID=42

# 理论端口
python3 -c "d=42; print('discovery', 7400+250*d); print('user traffic 起点', 7400+250*d+10)"

# 实际占用
ss -tunlp | awk '{print $5}' | grep -oE '[0-9]+$' | sort -n | uniq |
    awk '$1>=17900 && $1<18150'
```

实测输出：

```text
17900
17910
17911
17912
17913
17914
17915
17918
17919
```

**② 数 participant**

```bash
# 17910 起、步长 2，每个 participant 一个
ss -tunlp | awk '{print $5}' | grep -oE '179[0-9][0-9]$' | sort -u |
    awk '$1>=17910' | wc -l
```

实测：**8**（对应 8 个 participant：3 个 ROS 节点 + CLI 工具等临时参与者）。

**③ 域隔离实测**

```bash
# 域 42
ROS_DOMAIN_ID=42 ros2 node list

# 域 43
ROS_DOMAIN_ID=43 ros2 node list
```

实测：

```text
域42: /camera/camera  /mini_camera_watchdog  /real_camera_monitor
域43: （空）
```

**判据**：能算出域 43 该占哪段端口，并解释为什么它看不到域 42。

> 注：域号相差 1，端口段就整体平移 250。所以"改个域号"不是改标签，
> 是**换了一整段端口**——这就是隔离强的原因，也是"域号打错就完全失联"的原因。

---

### 实验 14.2　发现延迟与跨机失败诊断

**目的**：测出发现耗时，并按清单排查跨机失败。

**① 测发现延迟**

```python
#!/usr/bin/env python3
"""测从节点启动到看见其他节点的耗时"""
import time
import rclpy
from rclpy.node import Node

rclpy.init()
n = Node('discovery_probe')
t0 = time.monotonic()
while time.monotonic() - t0 < 8.0:
    names = [x for x in n.get_node_names() if x != 'discovery_probe']
    if names:
        print('首次发现耗时 %.3f s: %s' % (time.monotonic() - t0, ', '.join(names[:3])))
        break
    rclpy.spin_once(n, timeout_sec=0.02)
n.destroy_node()
rclpy.shutdown()
```

实测：

```text
首次发现耗时: 0.478 s  (mini_camera_watchdog)
```

**这 0.478 秒就是 SPDP 的一个心跳周期量级。** 所以：

- **启动脚本里立刻发消息可能对端还没发现你** → 需要重试或等待；
- **测试里 `ros2 topic echo` 偶尔"没有输出"** 往往只是还没发现，不是没数据。

**② 跨机失败诊断（按表 14-4 顺序）**

```bash
# ① 域号
echo "本机 ROS_DOMAIN_ID=$ROS_DOMAIN_ID"
# 对端同样执行，比对数字

# ② 组播
ip route get 224.0.0.1        # 组播走哪块网卡
# 若两台机器跨路由器，组播基本不通，需改用单播发现配置

# ③ localhost only
env | grep ROS_LOCALHOST_ONLY

# ④ RMW
python3 -c "from rclpy.utilities import get_rmw_implementation_identifier as g; print(g())"
# 对端同样执行，必须一致
```

**③ 验证 `ROS_LOCALHOST_ONLY` 的陷阱**

```bash
# 默认
ros2 topic info /camera/camera/color/image_raw

# 强制回环
ROS_LOCALHOST_ONLY=1 ros2 topic info /camera/camera/color/image_raw
```

实测两者**完全相同**：

```text
默认              Publisher 1, Subscription 1
LOCALHOST_ONLY=1  Publisher 1, Subscription 1
```

**判据**：能解释为什么在本机上测不出这个变量的差别。

> 注意：这是"本机测试掩盖问题"的典型案例。
> 任何与网络路径有关的变量，都必须**跨机验证**，不能靠本机自测下结论。

---

## 五、练习

### 5.1 自测题

**① 简答**：域号从 42 改成 43，端口段变到哪？为什么改域号就"完全失联"？

<details><summary>答案</summary>

discovery 从 17900 变为 18150，user traffic 从 18160 起。
两段端口不重叠，双方的发现组播包发到不同端口，物理上收不到，
因此连"对方存在"都不知道。

</details>

**② 简答**：一个进程里创建了 3 个 Node，会产生几个 participant？

<details><summary>答案</summary>

3 个。participant 是节点级的，不是进程级的。可用 `ss` 数 17910 起的端口来验证。

</details>

**③ 简答**：为什么 `ROS_LOCALHOST_ONLY=1` 在本机上测不出差别？

<details><summary>答案</summary>

本机节点之间的通信本来就经过回环接口，限制到回环不会改变可见性。
该变量只影响"是否走非回环网卡"，所以只有跨机才能观察到差别。

</details>

**④ 简答**：brain 给力传感器单独配 transport，解决的是什么问题？

<details><summary>答案</summary>

三件事：多网卡机器上默认网卡可能选错；大流量话题（相机/雷达）会挤占小流量话题；
显式配置使换机器时行为可复现。`useBuiltinTransports=false` 是确保不走默认路径的关键。

</details>

### 5.2 动手题

**① 给本工程加一个 per-node transport 配置**

参照 brain 的 `fastdds_udp.xml`，为 `real_camera_monitor` 单独指定 transport，
并用 `FASTRTPS_DEFAULT_PROFILES_FILE` 加载。验证端口是否仍落在 17910 段。

**② 做一个"域号自检"脚本**

启动时打印：`ROS_DOMAIN_ID`、理论 discovery 端口、实际监听端口、participant 数。
若实际端口与理论不符，退出码非零。

**③ 跨机发现的单播方案**

查阅 Fast DDS 的 `initialPeersList` 配置，写一份 XML，让两台**不跨组播**的机器
通过指定 IP 单播发现彼此。

---

## 六、小结

1. **RMW 是 ROS 与 DDS 之间的适配层**。换 RMW 换的是发现与传输实现，ROS 概念不变。
2. **Domain → 端口段**：`7400 + 250 × domain`。本工程域 42 实测端口 17900，公式吻合。
3. **Participant 是节点级的**，不是进程级；每个占一个 user-traffic 端口（从 +10 起，步长 2）。
4. **发现分 SPDP 与 SEDP 两阶段**，本工程实测首次发现 **0.478 s**。
5. **跨机失败按四步查**：域号 → 组播 → `ROS_LOCALHOST_ONLY` → RMW。
6. **`ROS_LOCALHOST_ONLY` 在本机测不出差别**——网络相关的变量必须跨机验证。
7. **brain 给力传感器单独配 transport**：解决多网卡选错、大流量挤占、行为不可复现三个问题。

---

## 七、10 分钟复现清单

```bash
# 准备
source /opt/ros/humble/setup.bash
source ~/mini_robot/30_ros_ws/install/setup.bash
export ROS_DOMAIN_ID=42

# ① 确认 RMW（30 秒）
python3 -c "from rclpy.utilities import get_rmw_implementation_identifier as g; print(g())"
# 预期：rmw_fastrtps_cpp

# ② 端口与公式对账（1 分钟）
python3 -c "d=42; print('理论', 7400+250*d)"
ss -tunlp | awk '{print $5}' | grep -oE '179[0-9][0-9]$' | sort -u
# 预期：包含 17900 与 17910+

# ③ 数 participant（1 分钟）
ss -tunlp | awk '{print $5}' | grep -oE '179[0-9][0-9]$' | sort -u |
    awk '$1>=17910' | wc -l

# ④ 域隔离（2 分钟）
ROS_DOMAIN_ID=42 ros2 node list
ROS_DOMAIN_ID=43 ros2 node list
# 预期：42 有节点，43 为空

# ⑤ 发现延迟（1 分钟，跑实验 14.2 的脚本）
python3 ~/mini_robot/learn_markdown/实验脚本/第14章_DDS/discovery_latency.py
# 预期：0.3~1.0 s

# ⑥ localhost 陷阱（1 分钟）
ROS_LOCALHOST_ONLY=1 ros2 topic info /camera/camera/color/image_raw
# 预期：与默认相同（本机测不出差别）
```

**表 14-5　复现清单的预期结果**

| 步骤 | 预期 | 若不符 |
|---|---|---|
| RMW | `rmw_fastrtps_cpp` | 环境里设了 `RMW_IMPLEMENTATION` |
| 端口 | 17900 + 17910 起 | 域号不对 |
| participant | 3–10 个 | 有僵尸节点 |
| 域隔离 | 43 为空 | 域号没生效，检查 export |
| 发现延迟 | 0.3–1.0 s | 组播异常或机器负载极高 |
| localhost | 与默认相同 | 说明本机测不出，符合预期 |
