# 第 09 章 QoS（服务质量）

> 篇：第 2 篇 ROS 2 核心｜前置：第 07 章
> brain 对应：`color_qos: "default"`、`getRMWQosProfileFromString()`、`/tf_static` 的 *transient_local*

## 一、学习目标

- [ ] 说清 *QoS* 的三个核心策略（*Reliability* / *Durability* / *History*）
- [ ] 记住 *QoS* 兼容性矩阵，能判断 4 种组合中哪一种不连通
- [ ] 理解不兼容时表现为**静默失败**：无报错、无警告，仅收不到数据
- [ ] 会用 *transient_local* 使晚启动的订阅者收到历史数据
- [ ] 能在 brain 的 YAML 配置中定位并修改 *QoS*

---

## 二、概念

### 2.1 QoS 的定位

*QoS*（*Quality of Service*，服务质量）是发布者与订阅者之间关于传输质量的约定：发布者声明自身可提供的质量，订阅者声明自身所要求的质量，二者须满足兼容性规则方可建立连接，见图 9-1。

```
发布者：声明可提供的质量（reliable / best_effort / ...）
订阅者：声明所要求的质量（必须 reliable / 尽力即可 / ...）
  → 按兼容性规则比对双方的声明
  → 满足：建立连接，数据可传输
  → 不满足：不建立连接，无数据传输
```

**图 9-1　QoS 契约的匹配过程**

**QoS 不是性能调优参数，而是通信契约；契约不匹配时连接根本无法建立。** 这一区分是本章全部现象的前提：凡出现"订阅者收不到数据"的故障，均应优先检查双方 *QoS*，而非网络或业务代码。

### 2.2 三个核心策略

*QoS* 由若干相互独立的策略组成，其中三个决定最基本的通信行为，见表 9-1。

**表 9-1　三个核心 QoS 策略**

| 策略 | 可选值 | 含义 |
|---|---|---|
| *Reliability* | `RELIABLE` / `BEST_EFFORT` | 保证送达 / 尽力而为（允许丢弃） |
| *Durability* | `VOLATILE` / `TRANSIENT_LOCAL` | 不保存历史 / 保存历史供晚到的订阅者读取 |
| *History* | `KEEP_LAST(n)` / `KEEP_ALL` | 仅保留最近 n 条 / 保留全部 |

另有三个进阶策略，本章不展开，其职责见表 9-2。

**表 9-2　三个进阶 QoS 策略**

| 策略 | 作用 |
|---|---|
| *Deadline* | 判定多久未收到数据即为超时 |
| *Lifespan* | 判定数据在发布后多久过期 |
| *Liveliness* | 判定对端是否仍然存活 |

**三个核心策略分别回答"是否保证送达""是否保存历史""保留多少条"三个问题**，其余策略均建立在此基础之上。

### 2.3 兼容性规则与实测矩阵

兼容性判定的唯一依据是订阅者的要求与发布者的承诺之间的相对高低，见图 9-2。

```
订阅者的要求 ≤ 发布者的承诺  → 兼容
订阅者的要求 > 发布者的承诺  → 不兼容
```

**图 9-2　QoS 兼容性的判定依据**

*Reliability* 的 4 种组合实测结果见表 9-3，每组运行 20 秒。

**表 9-3　Reliability 四种组合的兼容性与实测接收数**

| # | 发布者 | 订阅者 | 是否兼容 | 实测接收 |
|---|---|---|---|---|
| 1 | `BEST_EFFORT` | `RELIABLE` | **不兼容** | **0 条** |
| 2 | `RELIABLE` | `RELIABLE` | 兼容 | 8 条 |
| 3 | `RELIABLE` | `BEST_EFFORT` | 兼容 | 20 条 |
| 4 | `BEST_EFFORT` | `BEST_EFFORT` | 兼容 | 20 条 |

**表中仅第 1 组不兼容，其判据可归结为一句话：订阅者要求"保证送达"，而发布者只承诺"尽力而为"，承诺不足以覆盖要求。** 其余三组的共同点是订阅者的要求均不高于发布者的承诺。

> 注：接收条数的绝对值随启动时序变化（第 2 组为 8 条，第 3、4 组为 20 条），判定兼容性的依据是"是否持续收到数据"，与条数多少无关。

可将发布者视为服务提供方、订阅者视为服务使用方：使用方所需的质量等级高于提供方所能承诺的等级，则契约不成立。该表述可作为记忆表 9-3 的依据。

### 2.4 不兼容时的静默失败

不兼容的后果并非连接报错，而是不建立连接。实测 *BEST_EFFORT* 发布者与 *RELIABLE* 订阅者配对，双方的 *QoS* 报告如下：

```
Publisher count: 1 Reliability: BEST_EFFORT
Subscription count: 1 Reliability: RELIABLE
```

订阅者日志输出为：

```
  已收到 0 条
  已收到 0 条
  已收到 0 条
  已收到 0 条
```

**该过程无报错、无警告、无"连接失败"提示，订阅者仅持续等待永不到达的数据。** 这是本节的核心结论：*QoS* 不匹配在系统层面不产生任何异常，故属于最易耗费调试时间的故障类型。静默失败的观测特征与常规故障的对照见表 9-4。

**表 9-4　静默失败与常规通信故障的观测对照**

| 观测项 | 常规通信故障 | *QoS* 不兼容 |
|---|---|---|
| 发布者状态 | 报错或退出 | 正常发布 |
| 订阅者状态 | 报错或退出 | 正常等待 |
| 日志 | 有错误信息 | **无任何提示** |
| 数据 | 部分或全部丢失 | 全部收不到 |

排查手段为主动查询双方的 *QoS* 配置，下列命令须成对使用：

```bash
ros2 topic info -v <话题>    # 查看发布者与订阅者的 Reliability 是否匹配
ros2 node info <节点>        # 查看节点声明的 QoS
```

> 注意：*QoS* 不兼容不触发任何日志，故"日志无异常"不能作为通信正常的依据；须以 `ros2 topic info -v` 的输出为判据。

### 2.5 Durability 与晚启动的订阅者

*Durability* 决定发布者是否保存已发送的数据、供后到的订阅者读取。实测条件为发布频率 2 Hz、发布者先运行 3 秒后再启动订阅者，结果见表 9-5。

**表 9-5　Durability 对晚启动订阅者的影响**

| *Durability* | 订阅者启动后第 1 秒收到 | 说明 |
|---|---|---|
| `VOLATILE`（默认） | 2 条 | 仅包含订阅之后发布的数据 |
| `TRANSIENT_LOCAL` | **8 条** | **包含订阅之前已发布的 6 条历史数据** |

**`TRANSIENT_LOCAL` 使晚启动的订阅者能够获得订阅之前的历史数据，`VOLATILE` 不具备该能力。** 该策略的典型用途见表 9-6。

**表 9-6　transient_local 的典型用途**

| 话题 | 采用 *transient_local* 的原因 |
|---|---|
| `/tf_static` | 晚启动的节点须获得静态变换，否则 *TF* 查询不到结果 |
| `/parameter_events` | 晚启动的节点须获知当前参数状态 |
| `camera_info` | 晚启动的消费者须获得相机内参，不必等待下一帧 |

`/tf_static` 采用 *transient_local* 的必然性可归纳为三步：

1. *TF* 静态变换仅在启动时发布一次；
2. 若采用 `VOLATILE`，晚启动的节点将永远收不到该变换；
3. 因此必须以 `TRANSIENT_LOCAL` 保存，供后到的订阅者读取。

> 注：`TRANSIENT_LOCAL` 所保存的历史条数由 *History* 的 *Depth* 决定；实验中的 6 条历史即发布者在该 *Depth* 内缓存的数据。

### 2.6 常用 QoS 预设

ROS 2 预置了若干 *QoS* 组合，见表 9-7。

**表 9-7　常用 QoS 预设**

| 预设 | *Reliability* | *Durability* | 适用场景 |
|---|---|---|---|
| `rmw_qos_profile_default` | `RELIABLE` | `VOLATILE` | 通用（默认） |
| `rmw_qos_profile_sensor_data` | `BEST_EFFORT` | `VOLATILE` | 传感器数据（相机 / 雷达 / *IMU*） |
| `rmw_qos_profile_parameters` | `RELIABLE` | `VOLATILE` | 参数 |
| `rmw_qos_profile_services_default` | `RELIABLE` | `VOLATILE` | 服务 |
| `rmw_qos_profile_system_default` | 由实现决定 | 由实现决定 | 系统级 |

**ROS 2 的惯例是传感器数据采用 `rmw_qos_profile_sensor_data`（*BEST_EFFORT*），但相当多的驱动默认采用 `rmw_qos_profile_default`（*RELIABLE*），二者不一致即构成隐藏的兼容性风险。**

> 注意：预设只是"默认值"，不改变兼容性规则。发布端与订阅端选取同一预设，才可保证兼容；仅依据"惯例"选型而不核对对端，正是本章反复强调的故障来源。

---

## 三、brain 工程对照

### 3.1 QoS 配置的字符串映射

brain 将 *QoS* 以字符串形式写入配置，由 `utils.cpp` 中的 `getRMWQosProfileFromString()` 映射为对应的预设，映射关系见表 9-8。

**表 9-8　QoS 字符串与预设的映射**

| 输入字符串（转大写后比较） | 返回的预设 | 源码注释 |
|---|---|---|
| `SYSTEM_DEFAULT` | `rmw_qos_profile_system_default` | — |
| `DEFAULT` | `rmw_qos_profile_default` | `RELIABLE` |
| `PARAMETER_EVENTS` | `rmw_qos_profile_parameter_events` | — |
| `SERVICES_DEFAULT` | `rmw_qos_profile_services_default` | — |
| `PARAMETERS` | `rmw_qos_profile_parameters` | — |
| `SENSOR_DATA` | `rmw_qos_profile_sensor_data` | `BEST_EFFORT` |

源码如下：

```cpp
rmw_qos_profile_t getRMWQosProfileFromString(const std::string &str_qos) {
  std::string upper = 转大写(str_qos);
  if (upper == "SYSTEM_DEFAULT") return rmw_qos_profile_system_default;
  if (upper == "DEFAULT") return rmw_qos_profile_default; // RELIABLE
  if (upper == "PARAMETER_EVENTS") return rmw_qos_profile_parameter_events;
  if (upper == "SERVICES_DEFAULT") return rmw_qos_profile_services_default;
  if (upper == "PARAMETERS") return rmw_qos_profile_parameters;
  if (upper == "SENSOR_DATA") return rmw_qos_profile_sensor_data; // BEST_EFFORT
  // 不认识就报错（不是静默忽略）
  RCLCPP_ERROR_STREAM(logger, "Invalid QoS profile: " << upper << ". Using default.");
  return rmw_qos_profile_default;
}
```

非法输入的处理流程为：

1. 配置写错（例如 `"sensor_data "` 末尾带空格），无法匹配任何分支；
2. 由 `RCLCPP_ERROR_STREAM` 输出错误日志，可在日志中观察到；
3. 函数回退到 `rmw_qos_profile_default`，节点继续运行。

**相对于静默忽略，该设计在配置写错时给出可观测的错误并显式回退，属于更稳妥的工程处理方式。**

### 3.2 相机 QoS 的配置项

`common.yaml` 中的相关注释（第 57–60 行）与默认值如下：

```yaml
# [color|depth|ir]_qos, and [color|depth|ir]_camera_info_qos
# 和 [point_cloud_qos] 是 ROS 2 消息的 QoS 设置。
# 它们分别对应 rmw_qos_profile_system_default, rmw_qos_profile_default,
# rmw_qos_profile_parameter_events, rmw_qos_profile_services_default,
# rmw_qos_profile_parameters, 和 SENSOR_DATA。

color_qos: "default"
color_camera_info_qos: "default"
depth_qos: "default"
point_cloud_qos: "default"
```

各数据流的 *QoS* 配置项彼此独立，见表 9-9。

**表 9-9　相机各数据流的 QoS 配置项**

| 数据流 | 配置项 | 默认值 |
|---|---|---|
| 彩色图像 | `color_qos` | `"default"` |
| 彩色相机内参 | `color_camera_info_qos` | `"default"` |
| 深度图像 | `depth_qos` | `"default"` |
| 点云 | `point_cloud_qos` | `"default"` |

**每一路数据流均有独立的 *QoS* 配置项，说明厂商已识别到不同流对传输质量的需求并不相同。**

> 注：上述默认值均为 `"default"`，经表 9-8 映射后即 `rmw_qos_profile_default`，其 *Reliability* 为 `RELIABLE`、*Durability* 为 `VOLATILE`。

### 3.3 项目实际状态与风险

brain 项目自身的 `config/camera.yaml` 共 41 行，内容（节选）如下：

```yaml
# Orbbec Gemini 335Lg GMSL2 启动参数
uvc_backend: v4l2
enable_depth: true
enable_color: true
enable_point_cloud: false
enable_accel: true
enable_gyro: true
enable_publish_extrinsic: true
...
```

**该文件中未配置任何 *QoS* 项。** 由此可得三条递推结论：

1. 项目 `camera.yaml` 不写 *QoS*；
2. 于是采用 vendor 默认值 `"default"`，即 `rmw_qos_profile_default`；
3. 因此 brain 的相机节点是 *RELIABLE* 发布者。

现有状态与改动后的风险见表 9-10。

**表 9-10　color_qos 取值对下游订阅者的影响**

| 情况 | 结果 |
|---|---|
| 下游订阅者使用 `RELIABLE`（默认） | 可收到 |
| 下游订阅者使用 `qos_profile_sensor_data`（*BEST_EFFORT*） | 可收到（订阅者要求低于发布者承诺） |
| `color_qos` 改为 `"SENSOR_DATA"` | **全部以 `RELIABLE` 订阅的下游立即收不到，且无报错** |

> 注意：brain 当前为 *RELIABLE* 发布者；一旦将 `color_qos` 改为 `"SENSOR_DATA"`，所有以 *RELIABLE* 订阅的下游节点将立即收不到数据，且**不产生任何报错**。此即"修改一个字符串使整条链路静默中断"的真实风险。

工程建议为：

1. 传感器数据（相机 / 雷达 / *IMU*）统一采用 `SENSOR_DATA`（*BEST_EFFORT*）；
2. 若作此改动，须**同时**保证全部下游订阅者采用相同的 *QoS*；
3. 否则保持 `"default"`（*RELIABLE*），以维持向后兼容。

**发布端的 *QoS* 变更具有全局传导性，必须在掌握全部下游订阅配置之后方可实施。**

---

## 四、实验

> 注：每组实验约需 20 秒；每组结束后以 `Ctrl+C` 终止进程，再进入下一组。

### 实验 09.1　查看当前 QoS

**目的**：确认现有节点实际采用的 *QoS* 配置。

**步骤**：

```bash
# 终端 A：启动发布者与订阅者
source /opt/ros/humble/setup.bash && source ~/mini_robot/30_ros_ws/install/setup.bash
ros2 run mini_camera camera_publisher &
ros2 run mini_camera camera_subscriber &

# 终端 B：查看详细 QoS
source /opt/ros/humble/setup.bash && source ~/mini_robot/30_ros_ws/install/setup.bash
ros2 topic info -v /camera/color/image_raw
```

实测输出：

```
Publisher count: 1
  QoS profile:
    Reliability: RELIABLE
    History (Depth): UNKNOWN
    Durability: VOLATILE
    Lifespan: Infinite
    Deadline: Infinite
    Liveliness: AUTOMATIC

Subscription count: 1
  QoS profile:
    Reliability: RELIABLE
    Durability: VOLATILE
```

**判据**：能指出当前节点所采用的 *Reliability* 与 *Durability* 取值。

---

### 实验 09.2　四种 QoS 组合（核心实验）

**目的**：直接观察 *QoS* 不兼容时的静默失败。

**脚本**：本书配套的 `qos_pub.py` / `qos_sub.py`，通过 `--reliability` 参数指定策略。四组组合与预期现象见表 9-11，每组各开两个终端。

**表 9-11　实验 09.2 的四组组合与预期现象**

| 组 | 发布者 `--reliability` | 订阅者 `--reliability` | 预期现象 |
|---|---|---|---|
| 1 | `best_effort` | `reliable` | `已收到 0 条`，恒不变，无任何报错 |
| 2 | `reliable` | `reliable` | `已收到 4 条` → `8 条` → 递增 |
| 3 | `reliable` | `best_effort` | 递增 |
| 4 | `best_effort` | `best_effort` | 递增 |

**第 1 组（不兼容）**

```bash
# 终端 A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability best_effort

# 终端 B（新标签页）
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability reliable
```

实测现象：订阅者每秒打印 `已收到 0 条`，**恒定不变，且无任何报错。**

**第 2 组（兼容）**

```bash
# 终端 A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability reliable

# 终端 B
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability reliable
```

实测现象：`已收到 4 条` → `8 条` → 递增。

**第 3 组（兼容）**

```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability reliable     # A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability best_effort   # B
```

实测现象：递增。

**第 4 组（兼容）**

```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability best_effort      # A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability best_effort      # B
```

实测现象：递增。

**判据**：能默写表 9-3 的兼容性矩阵，并解释 *BEST_EFFORT* 发布者与 *RELIABLE* 订阅者为何不兼容。

---

### 实验 09.3　transient_local：晚启动的订阅者收到历史

**目的**：验证订阅者晚启动仍可收到历史数据。

**脚本**：本书配套的 `qos_pub2.py` / `qos_sub2.py`，通过 `--durability` 参数指定策略。

**实验 A（`VOLATILE`，默认）**

```bash
# 终端 A：先启动发布者，等待 3 秒
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub2.py --durability volatile

# 终端 B：3 秒后才启动订阅者
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub2.py --durability volatile
```

实测现象：订阅者第 1 秒收到 **2 条左右**，仅含订阅之后发布的数据。

**实验 B（`TRANSIENT_LOCAL`）**

```bash
# 终端 A：先启动发布者，等待 3 秒
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub2.py --durability transient_local

# 终端 B：3 秒后才启动订阅者
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub2.py --durability transient_local
```

实测现象：订阅者第 1 秒收到 **8 条**，其中包含订阅之前的历史数据。

**判据**：能解释 `/tf_static` 为何必须采用 *transient_local*（见表 9-6 与 2.5 节的三步推导）。

本实验的结果可量化为 表 9-12 与 图 9-3。

**表 9-12　迟到订阅者的实测接收情况**

| durability | 收到历史消息 | 收到新消息 |
|---|---|---|
| `VOLATILE` | **0** | 82 |
| `TRANSIENT_LOCAL` | **8** | 72 |

**图 9-3　durability 对迟到订阅者的影响**

![图 9-3　TRANSIENT_LOCAL 会回放历史](../img/ch09_qos_durability.png)

发布端在订阅者加入**之前**已发出 20 条消息。`VOLATILE` 一条也收不到；
`TRANSIENT_LOCAL` 收到了 8 条历史（不满 10 是因为 history depth=10，
且部分样本在发布—订阅匹配完成前已被新数据挤出队列）。

> 注：这正是 `/tf_static` 必须用 `transient_local` 的原因——机器人坐标系由多个节点
> 分别发布静态变换，新加入的节点必须拿到"此前已确定"的历史，
> 否则永远只知道自己之后的那一半坐标系。

---

### 实验 09.4　在 brain 的配置中定位 QoS

**目的**：确定 *QoS* 的修改位置及其后果。

**步骤**（在 brain 上执行，不在虚拟机内）：

```bash
# ① 检索 QoS 配置项
grep -n "qos" ~/jibot_ros2_opensource/30_ros_ws/src/drivers/OrbbecSDK_ROS2/orbbec_camera/config/camera.yaml
# → 可能没有（即采用 vendor 默认值）

# ② 查看 vendor 的默认值
grep -n "color_qos" ~/jibot_ros2_opensource/30_ros_ws/src/drivers/OrbbecSDK_ROS2/orbbec_camera/config/common.yaml

# ③ 查看运行时的实际 QoS
ros2 topic info -v /camera/color/image_raw
```

**判据**：能说明修改 `color_qos` 将影响哪些下游节点，后果依据表 9-10 判定。

---

## 五、练习

### 5.1 自测题

**① 判断题**：*QoS* 不兼容时，ROS 2 会打印错误提示。

<details><summary>答案</summary>

错误。这是本章最需警惕之处：**完全静默**。发布者与订阅者"看起来均正常"，但数据一条也无法传递。必须用 `ros2 topic info -v` 主动检查双方的 *QoS* 是否匹配。

</details>

**② 简答题**：为什么 *BEST_EFFORT* 发布者与 *RELIABLE* 订阅者不兼容？

<details><summary>答案</summary>

订阅者要求"保证送达"，而发布者只承诺"尽力而为"。*DDS* 的兼容性规则要求：**订阅者的要求必须不高于发布者的承诺**，否则连接无法建立。反向组合（*RELIABLE* 发布 + *BEST_EFFORT* 订阅）兼容，因为发布者提供的质量高于订阅者的要求。

</details>

**③ 简答题**：*transient_local* 解决什么问题？

<details><summary>答案</summary>

使**晚启动的订阅者能够收到订阅之前发布的历史数据**（发布者按 *History* 的 *Depth* 保存最近若干条）。典型用途为 `/tf_static`（静态变换只发布一次，晚启动的节点必须能拿到）与 `/parameter_events`。

</details>

**④ 简答题**：传感器数据（相机 / 雷达）应采用 *RELIABLE* 还是 *BEST_EFFORT*？

<details><summary>答案</summary>

从**实时性**角度应采用 *BEST_EFFORT*：丢弃一两帧不影响后续处理，而重传会引入额外延迟。但**实际工程**中须考虑生态：若下游均采用默认的 *RELIABLE*，驱动亦采用 *RELIABLE* 最为安全。关键不在于"哪一个更优"，而在于**发布端与订阅端必须一致**。

</details>

**⑤ 简答题**：`getRMWQosProfileFromString` 遇到不认识的字符串时会怎样？

<details><summary>答案</summary>

打印 `RCLCPP_ERROR`（可在日志中看到），随后回退到 `rmw_qos_profile_default`。这是合理的设计：配置写错时**显式报错**，而非静默忽略。

</details>

### 5.2 动手题

**①** 用 `ros2 topic info -v` 检查 `/tf` 与 `/tf_static` 的 *QoS* 差异。

<details><summary>提示</summary>

```bash
ros2 topic info -v /tf        # → Durability: VOLATILE
ros2 topic info -v /tf_static # → Durability: TRANSIENT_LOCAL
```

该结果验证了"静态变换必须采用 *transient_local*"这一结论（见表 9-6）。

</details>

**②** 将 `camera_subscriber.py` 改为使用 `qos_profile_sensor_data`（*BEST_EFFORT*），观察能否继续收到数据并解释原因。

<details><summary>提示</summary>

```python
from rclpy.qos import qos_profile_sensor_data
self.create_subscription(Image, '/camera/color/image_raw', self.on_image,
                         qos_profile_sensor_data)   # BEST_EFFORT
```

仍能收到：发布者为 *RELIABLE*，其提供的质量高于订阅者的要求，契约成立。

</details>

**③** 将 `camera_publisher.py` 改为 *BEST_EFFORT*，订阅者保持默认，观察结果。

<details><summary>提示</summary>

```python
from rclpy.qos import QoSProfile, ReliabilityPolicy
qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
self.create_publisher(Image, '/camera/color/image_raw', qos)
```

结果：**订阅者收不到任何数据，且无报错**，即表 9-3 第 1 组的复现。

</details>

**上述三题分别对应本章三个核心结论：静默失败的可观测性、兼容性的方向性、以及发布端改动向下游的传导性。**

---

## 六、小结

1. **QoS 是通信契约而非性能调优项**：契约不匹配，连接无法建立。
2. **三个核心策略**：*Reliability*（是否保证送达）、*Durability*（是否保存历史）、*History*（保留几条）。
3. **兼容性矩阵**：订阅者的要求不高于发布者的承诺方可兼容；*BEST_EFFORT* 发布 + *RELIABLE* 订阅不兼容。
4. **不兼容即静默失败**：无报错、无警告，只是永远收不到数据。
5. **排查手段**：以 `ros2 topic info -v` 核对双方的 *QoS*，不以日志有无异常为判据。
6. **`transient_local`** 使晚启动的订阅者收到历史数据（实测由 2 条增至 8 条）。
7. **`/tf_static` 必须采用 `transient_local`**，否则晚启动的节点拿不到静态变换。
8. **brain 的做法**：*QoS* 是 YAML 中的字符串（`"default"` / `"SENSOR_DATA"`），经 `getRMWQosProfileFromString()` 映射；写错时输出 `RCLCPP_ERROR` 并回退到 `rmw_qos_profile_default`。
9. **brain 的实际状态**：项目 `camera.yaml` 未配置 *QoS*，故采用 vendor 默认的 *RELIABLE*。
10. **真实风险**：修改一个 *QoS* 字符串即可使整条链路静默中断。
