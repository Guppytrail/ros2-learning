# 第 09 章 QoS（服务质量）

> 篇：第 2 篇 ROS 2 核心 | 前置：第 07 章
> brain 对应：`color_qos: "default"`、`getRMWQosProfileFromString()`、`/tf_static` 的 transient_local

## 一、学习目标

- [ ] 说清 QoS 的三个核心策略（Reliability / Durability / History）
- [ ] 记住 **QoS 兼容性矩阵**（4 种组合哪个通哪个不通）
- [ ] ⭐⭐ 理解**不兼容时是静默失败**（没有报错，只是收不到）
- [ ] 会用 `transient_local` 让晚启动的订阅者收到历史数据
- [ ] 能在 brain 的 YAML 里找到并改 QoS 配置

---

## 二、概念

### 2.1 QoS 是什么

**QoS = Quality of Service，"通信质量的约定"。**

```
发布者："我能提供这样的服务（可靠 / 尽力 / ...）"
订阅者："我需要这样的服务（必须可靠 / 尽力就行 / ...）"
    ↓
⭐ 两者"对上"才能通信（兼容性规则）
```

**⭐⭐ 关键认知：QoS 不是"性能调优"，是**通信契约**。契约不匹配，连接都建立不了。**

### 2.2 三个核心策略

| 策略 | 可选值 | 含义 |
|---|---|---|
| **Reliability** | `RELIABLE` / `BEST_EFFORT` | 保证送达 / 尽力而为（可丢） |
| **Durability** | `VOLATILE` / `TRANSIENT_LOCAL` | 不保存历史 / ⭐ **保存历史给晚来的订阅者** |
| **History** | `KEEP_LAST(n)` / `KEEP_ALL` | 只留最近 n 条 / 全留 |

**⭐ 还有三个进阶策略（本章不展开）：**
- `Deadline`：多久没数据算超时
- `Lifespan`：数据多久过期
- `Liveliness`：怎么判断对方还活着

### 2.3 ⭐⭐⭐ QoS 兼容性矩阵（实测）

**`Reliability` 的 4 种组合：**

| # | 发布者 | 订阅者 | 能通吗 | 实测收到 |
|---|---|---|---|---|
| **1** | **BEST_EFFORT** | **RELIABLE** | ❌ ⭐ **不兼容** | **0 条** |
| 2 | RELIABLE | RELIABLE | ✅ | 8 条 |
| 3 | RELIABLE | BEST_EFFORT | ✅ | 20 条 |
| 4 | BEST_EFFORT | BEST_EFFORT | ✅ | 20 条 |

**⭐⭐ 规律：**
```
订阅者的要求 ≤ 发布者的承诺  →  兼容
    ↓
RELIABLE 订阅者要求"保证送达"
BEST_EFFORT 发布者只承诺"尽力"
    → 承诺不够 → ❌ 不兼容
```

**⭐⭐⭐ 一句话记法：**
> **发布者是"供应商"，订阅者是"客户"。客户要求的质量标准高于供应商能提供的 → 交易不成立。**

### 2.4 ⭐⭐⭐ 不兼容时是**静默失败**（最坑）

**实测：BEST_EFFORT 发布 × RELIABLE 订阅**

```
Publisher count: 1   Reliability: BEST_EFFORT
Subscription count: 1 Reliability: RELIABLE

订阅者日志：
  已收到 0 条
  已收到 0 条
  已收到 0 条
  已收到 0 条
```

**⭐⭐ 关键：**
```
没有报错！
没有警告！
没有"连接失败"提示！
    ↓
订阅者只是安静地等待着，永远等不到数据
    ↓
⭐ 这就是最容易浪费半天的 bug
```

**⭐ 排查方法：**
```bash
ros2 topic info -v <话题>      # ⭐ 看双方的 Reliability 是否匹配
ros2 node info <节点>          # 看节点的 QoS
```

### 2.5 ⭐ `transient_local`：晚来的订阅者能收到历史

**实测（发布者 2 Hz，先跑 3 秒再启动订阅者）：**

| durability | 订阅者启动后第 1 秒收到 | 说明 |
|---|---|---|
| **`VOLATILE`**（默认） | **2 条** | 只有订阅之后发的 |
| **`TRANSIENT_LOCAL`** | ⭐ **8 条** | **包含了订阅前的 6 条历史！** |

**⭐⭐ 用途：**

| 场景 | 为什么用 transient_local |
|---|---|
| **`/tf_static`** | ⭐ 晚启动的节点也要拿到静态变换（不然 TF 查不到） |
| **`/parameter_events`** | 晚启动的节点要知道当前参数状态 |
| **`camera_info`** | 晚启动的消费者要拿到内参（不用等下一帧） |

**⭐⭐⭐ 这就是为什么 `/tf_static` 的 QoS 是 `transient_local`：**
```
TF 静态变换只在启动时发一次
    ↓
如果用 VOLATILE，晚启动的节点永远收不到
    ↓
⭐ 必须用 TRANSIENT_LOCAL 保存起来
```

### 2.6 常用 QoS 预设

| 预设 | Reliability | Durability | 适用 |
|---|---|---|---|
| `rmw_qos_profile_default` | RELIABLE | VOLATILE | 通用（默认） |
| **`rmw_qos_profile_sensor_data`** | ⭐ **BEST_EFFORT** | VOLATILE | ⭐ **传感器数据**（相机/雷达/IMU） |
| `rmw_qos_profile_parameters` | RELIABLE | VOLATILE | 参数 |
| `rmw_qos_profile_services_default` | RELIABLE | VOLATILE | 服务 |
| `rmw_qos_profile_system_default` | 实现决定 | 实现决定 | 系统级 |

**⭐⭐ 注意：ROS 2 惯例是"传感器数据用 sensor_data（BEST_EFFORT）"，但**很多驱动默认用 default（RELIABLE）** —— 这就是隐藏的坑。**

---

## 三、brain 工程对照

### 3.1 QoS 是"可配置字符串"

**`utils.cpp` 里的映射：**

```cpp
rmw_qos_profile_t getRMWQosProfileFromString(const std::string &str_qos) {
  std::string upper = 转大写(str_qos);
  if (upper == "SYSTEM_DEFAULT")   return rmw_qos_profile_system_default;
  if (upper == "DEFAULT")          return rmw_qos_profile_default;       // RELIABLE
  if (upper == "PARAMETER_EVENTS") return rmw_qos_profile_parameter_events;
  if (upper == "SERVICES_DEFAULT") return rmw_qos_profile_services_default;
  if (upper == "PARAMETERS")       return rmw_qos_profile_parameters;
  if (upper == "SENSOR_DATA")      return rmw_qos_profile_sensor_data;   // ⭐ BEST_EFFORT
  // ⭐ 不认识就报错（不是静默忽略）
  RCLCPP_ERROR_STREAM(logger, "Invalid QoS profile: " << upper << ". Using default.");
  return rmw_qos_profile_default;
}
```

**⭐ 这个设计值得学：**
```
配置写错（比如 "sensor_data " 带空格）
    ↓
⭐ 报 RCLCPP_ERROR（能在日志里看到）
    ↓
然后回退到 default
    ↓
比起静默忽略，这是好设计
```

### 3.2 相机 QoS 的配置项

**`common.yaml` 里的注释（L57-60）：**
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

**⭐⭐ 每个流都有独立的 QoS 配置项 —— 说明厂商知道不同流需求不同。**

### 3.3 ⭐⭐⭐ 项目实际状态（关键）

**我们检查了项目自己的 `config/camera.yaml`（41 行）：**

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

**⭐⭐ 没有配置任何 qos！**

```
项目 camera.yaml 不写 qos
    ↓
用 vendor default = "default" = RELIABLE
    ↓
⭐ 所以 brain 的相机是 RELIABLE 发布者
```

**⭐⭐⭐ 这个状态的风险：**

| 情况 | 结果 |
|---|---|
| 下游订阅者用 `RELIABLE`（默认） | ✅ 能收到 |
| 下游订阅者用 `qos_profile_sensor_data`（BEST_EFFORT） | ✅ 能收到（客户要求低） |
| ⚠️ **如果哪天把 `color_qos` 改成 `"SENSOR_DATA"`** | ⚠️ **所有用 RELIABLE 订阅的下游立刻收不到！无报错！** |

**⭐ 这就是"改一个字符串，整条链路静默断掉"的真实风险。**

**⭐ 实际工程建议：**
```
传感器数据（相机/雷达/IMU）→ 统一用 SENSOR_DATA（BEST_EFFORT）
    ↓
但必须【同时】保证所有下游订阅者用同样的 QoS
    ↓
⭐ 或者：用 "default"（RELIABLE）保持向后兼容
```

---

## 四、实验（⭐ 亲手跑，每组 20 秒）

### 实验 09.1 看当前 QoS

**目的**：知道自己现在用的是什么。

**步骤**：
```bash
# 终端 A：启动发布者 + 订阅者
source /opt/ros/humble/setup.bash && source ~/mini_robot/30_ros_ws/install/setup.bash
ros2 run mini_camera camera_publisher &
ros2 run mini_camera camera_subscriber &

# 终端 B：⭐ 看详细 QoS
source /opt/ros/humble/setup.bash && source ~/mini_robot/30_ros_ws/install/setup.bash
ros2 topic info -v /camera/color/image_raw
```

**⭐ 你会看到：**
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

**⭐⭐ 判据**：能说出"我们现在的节点用的是哪个 Reliability/Durability"。

---

### 实验 09.2 ⭐⭐⭐ 4 种 QoS 组合（核心实验）

**目的**：亲眼看到 QoS 不兼容时的**静默失败**。

**脚本**（本书配套 `qos_pub.py` / `qos_sub.py`，支持 `--reliability` 参数）。

**⭐ 依次跑这 4 组，每组开两个终端：**

**第 1 组（⭐ 不兼容）**
```bash
# 终端 A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability best_effort

# 终端 B（新标签页）
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability reliable
```

**⭐ 你会看到：** 订阅者每秒打印 `已收到 0 条`，**永远不变，也没有任何报错！**

**第 2 组（兼容）**
```bash
# 终端 A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability reliable

# 终端 B
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability reliable
```
**⭐ 你会看到：** `已收到 4 条` → `8 条` → 递增

**第 3 组（兼容）**
```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability reliable       # A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability best_effort    # B
```
**⭐ 你会看到：** 递增

**第 4 组（兼容）**
```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub.py --reliability best_effort     # A
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub.py --reliability best_effort     # B
```
**⭐ 你会看到：** 递增

**⭐⭐ 判据**：能画出/背出兼容性矩阵，并解释"为什么 BEST_EFFORT 发布 + RELIABLE 订阅不兼容"。

**⚠️ 跑完每组记得 `Ctrl+C` 关掉。**

---

### 实验 09.3 ⭐⭐ `transient_local`：晚来的能收历史

**目的**：体验"订阅者晚启动也能收到历史数据"。

**脚本**（本书配套 `qos_pub2.py` / `qos_sub2.py`，支持 `--durability`）。

**实验 A（VOLATILE，默认）**
```bash
# 终端 A：先启动发布者，等 3 秒
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub2.py --durability volatile

# 终端 B：3 秒后才启动订阅者
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub2.py --durability volatile
```
**⭐ 你会看到：** 订阅者第 1 秒收到 **2 条左右**（只有订阅之后的）

**实验 B（⭐ TRANSIENT_LOCAL）**
```bash
# 终端 A：先启动发布者，等 3 秒
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_pub2.py --durability transient_local

# 终端 B：3 秒后才启动订阅者
python3 -u ~/mini_robot/learn_markdown/实验脚本/第09章_QoS/qos_sub2.py --durability transient_local
```
**⭐ 你会看到：** 订阅者第 1 秒收到 ⭐ **8 条**（含历史！）

**⭐⭐ 判据**：能解释"为什么 `/tf_static` 必须用 transient_local"。

---

### 实验 09.4 在 brain 的配置里找 QoS

**目的**：知道在哪改、改错的后果。

**步骤**（在 brain 上，不是 VM）：
```bash
# ① 找 QoS 配置项
grep -n "qos" ~/jibot_ros2_opensource/30_ros_ws/src/drivers/OrbbecSDK_ROS2/orbbec_camera/config/camera.yaml
# → 可能没有（用 vendor 默认）

# ② 看 vendor 的默认值
grep -n "color_qos" ~/jibot_ros2_opensource/30_ros_ws/src/drivers/OrbbecSDK_ROS2/orbbec_camera/config/common.yaml

# ③ ⭐ 看运行时的实际 QoS
ros2 topic info -v /camera/color/image_raw
```

**⭐⭐ 判据**：能说出"如果改 `color_qos` 会影响哪些下游"。

---

## 五、练习

### 5.1 自测题

**① 判断题**：QoS 不兼容时，ROS 2 会打印错误提示。
<details><summary>答案</summary>
❌ 错。这是最坑的地方 —— **完全静默**。发布者和订阅者都"看起来正常"，
但数据一条也传不过去。必须用 `ros2 topic info -v` 主动检查双方的 QoS 是否匹配。
</details>

**② 简答题**：为什么 BEST_EFFORT 发布者 + RELIABLE 订阅者不兼容？
<details><summary>答案</summary>
因为订阅者要求"保证送达"，而发布者只承诺"尽力而为"。
DDS 的兼容性规则要求：**订阅者的要求必须 ≤ 发布者的承诺**，否则连接建立不起来。
反过来（RELIABLE 发布 + BEST_EFFORT 订阅）是兼容的，因为发布者提供的质量高于客户要求。
</details>

**③ 简答题**：`transient_local` 解决什么问题？
<details><summary>答案</summary>
让**晚启动的订阅者能收到订阅之前发布的历史数据**（发布者会保存最近 N 条）。
典型用途：`/tf_static`（静态变换只发一次，晚启动的节点必须能拿到）、`/parameter_events`。
</details>

**④ 简答题**：传感器数据（相机/雷达）应该用 RELIABLE 还是 BEST_EFFORT？
<details><summary>答案</summary>
从**实时性**角度应该用 **BEST_EFFORT**（丢一两帧无所谓，不要重传引入延迟）。
但**实际工程**里要看生态：如果下游都用默认 RELIABLE，驱动也用 RELIABLE 最安全。
⭐ 关键不是"哪个更好"，而是**发布和订阅必须一致**。
</details>

**⑤ 简答题**：`getRMWQosProfileFromString` 遇到不认识的字符串会怎样？
<details><summary>答案</summary>
打印 `RCLCPP_ERROR`（能在日志里看到），然后回退到 `rmw_qos_profile_default`。
⭐ 这是好设计：配置写错时**报错**而不是静默忽略。
</details>

### 5.2 动手题

**①** 用 `ros2 topic info -v` 检查 `/tf` 和 `/tf_static` 的 QoS 有什么不同。
<details><summary>提示</summary>
```bash
ros2 topic info -v /tf          # → Durability: VOLATILE
ros2 topic info -v /tf_static   # → Durability: TRANSIENT_LOCAL  ⭐
```
⭐ 这就验证了"静态变换必须用 transient_local"。
</details>

**②** ⭐ 把 `camera_subscriber.py` 改成用 `qos_profile_sensor_data`（BEST_EFFORT），看还能不能收到数据，并解释为什么。
<details><summary>提示</summary>
```python
from rclpy.qos import qos_profile_sensor_data
self.create_subscription(Image, '/camera/color/image_raw', self.on_image,
                         qos_profile_sensor_data)   # BEST_EFFORT
```
⭐ 能收到 —— 因为发布者是 RELIABLE，提供质量高于客户要求。
</details>

**③** ⭐⭐ 把 `camera_publisher.py` 改成 BEST_EFFORT，订阅者保持默认，观察结果。
<details><summary>提示</summary>
```python
from rclpy.qos import QoSProfile, ReliabilityPolicy
qos = QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT)
self.create_publisher(Image, '/camera/color/image_raw', qos)
```
⭐ 结果：**订阅者收不到任何数据，且无报错！**
这就是实验 09.2 第 1 组的复现。
</details>

---

## 六、小结

1. **QoS = 通信契约**，不是性能调优；不匹配就连不上
2. **三个核心策略**：Reliability（可靠/尽力）、Durability（存不存历史）、History（留几条）
3. **⭐⭐ 兼容性矩阵**：订阅者要求 ≤ 发布者承诺 才兼容；`BEST_EFFORT` 发布 + `RELIABLE` 订阅 ❌
4. **⭐⭐⭐ 不兼容 = 静默失败**：无报错、无警告，只是永远收不到（最容易浪费半天）
5. **排查用 `ros2 topic info -v`** 看双方 QoS
6. **⭐ `transient_local`** 让晚启动的订阅者收到历史（实测：2 条 → 8 条）
7. **`/tf_static` 必须用 `transient_local`**，否则晚启动的节点拿不到静态变换
8. **brain 的做法**：QoS 是 YAML 里的字符串（`"default"` / `"SENSOR_DATA"`），
   通过 `getRMWQosProfileFromString()` 映射；写错会 `RCLCPP_ERROR` 并回退到 default
9. **⭐ brain 的实际状态**：项目 `camera.yaml` 不配 qos → 用 vendor 默认 **RELIABLE**
10. **真实风险**：改一个 QoS 字符串可能让整条链路静默断掉