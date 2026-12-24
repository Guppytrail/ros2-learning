# 第 07 章 网络与 IPC

> 篇：第 1 篇 Linux 与运行时 | 前置：第 06 章
> brain 对应：Livox 雷达 UDP（56100~56500）、DDS（FastDDS，端口 7400+）、jarvis（HTTP/MQTT）

## 一、学习目标

- [ ] 说清 socket 是什么、UDP 和 TCP 的本质差异
- [ ] 能从 `/proc/net/udp`、`ss`、`lsof`、`/proc/<pid>/fd` 四个视角看同一个 socket
- [ ] ⭐⭐ 理解 **ROS 2 的 DDS 底层就是 UDP socket**
- [ ] 看懂 `/proc/net/udp` 里的十六进制网络字节序端口
- [ ] 用实测数据解释"为什么雷达用 UDP 不用 TCP"

---

## 二、概念

### 2.1 socket 是什么

**socket = "通信端点"的文件描述符。**

```python
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # UDP
s.bind(("0.0.0.0", 56100))                             # 绑定到端口
data, addr = s.recvfrom(65535)                         # 阻塞收包
```

**⭐⭐ 和文件一样：它有 fd，可以 read/write/close。**

```python
s.fileno()      # 返回文件描述符（比如 3）
```

**⭐ 所以"网络通信"在 Linux 里和"读文件"是同一套抽象。**

### 2.2 ⭐ UDP vs TCP

| | **UDP** | **TCP** |
|---|---|---|
| 连接 | ❌ 无连接 | ✅ 三次握手 |
| 可靠性 | ❌ **不保证送达** | ✅ 保证（重传） |
| 顺序 | ❌ 不保证 | ✅ 保证 |
| **延迟** | ⭐ **低**（不重传） | 🔶 高（重传会卡） |
| 边界 | ✅ **有**（一次一个包） | ❌ 字节流（需自己分包） |
| 适用 | ⭐ **实时数据流**（雷达/视频/语音） | 文件传输/请求响应 |

**⭐⭐⭐ 选型口诀：**
```
丢了要紧吗？
  ├─ 要紧（文件、命令、配置） → TCP
  └─ 不要紧，但延迟要紧（点云、视频、音频） → UDP
        ↓
⭐ 雷达、相机流、语音都用 UDP
⭐ HTTP、SSH、文件传输用 TCP
```

### 2.3 ⭐⭐ socket 在内核里的四个视角（实测）

**同一个 UDP socket，四种看法：**

| 视角 | 命令 | 看到什么 |
|---|---|---|
| **socket 列表** | `ss -ulpn` | `0.0.0.0:56100` + pid/fd |
| **内核详细** | `ss -ulpn -e` | + `ino:165613`、`cgroup:...` |
| **内核原始表** | `/proc/net/udp` | `00000000:DB24 ... inode 165613` |
| **进程 fd 表** | `ls -l /proc/<pid>/fd` | `3 -> socket:[165613]` |

**⭐⭐ 关键：`inode` 号是**四条线索的纽带**：**

```
代码 socket() → 内核创建 socket 对象，分配 inode 165613
    ↓
/proc/<pid>/fd/3  →  socket:[165613]
/proc/net/udp     →  ... 165613 ...
ss -e             →  ino:165613
lsof              →  ... 165613 ...
```

### 2.4 ⭐⭐ `/proc/net/udp` 的三个坑

**实测输出：**
```
sl  local_address rem_address   st tx_queue rx_queue ... uid timeout inode
137: 00000000:DB24 00000000:0000 07 ...                  1000        0 165613
```

| 坑 | 说明 |
|---|---|
| **① 地址是十六进制** | `00000000` = `0.0.0.0` |
| **② 端口是十六进制** | `DB24` = `0xDB24` = **56100** |
| **③ 字节序是网络序（大端）** | 但字段本身按主机字节序显示，容易看错 |

**⭐ 换算示例：**
```python
56100 = 0xDB24        # 端口转十六进制
7400  = 0x1CE8        # DDS 发现端口
```

**⭐ 还有 `st`（状态）字段：**
- UDP 的 `07` = `TCP_CLOSE`（UDP 无连接，借用这个状态表示"监听中"）

### 2.5 ⭐⭐⭐ 重大发现：ROS 2 的 DDS 就是 UDP socket

**实测 `ss -ulpn` 输出：**
```
0.0.0.0:7400     python3 pid=17050 fd=12    ← ros2-daemon
0.0.0.0:7416     python3 pid=17050 fd=13
0.0.0.0:7417     python3 pid=17050 fd=15
192.168.40.138:35051  python3 pid=17050 fd=17
```

**⭐ PID 17050 的身份：**
```
/usr/bin/python3 -c from ros2cli.daemon.daemonize import main;
    main() --name ros2-daemon --ros-domain-id 0 --rmw-implementation rmw_fastrtps_cpp
```

**⭐⭐⭐ 结论：**

> **ROS 2 的"话题（topic）"是抽象，**DDS 的 UDP socket 是实体**。**
>
> **`/camera/color/image_raw` 上的图像数据，物理上就是从 `7400`/`7416` 这些 UDP 端口流出去的。**

**⭐ 这解释了三个现象：**

| 现象 | 原因 |
|---|---|
| **`ROS_DOMAIN_ID` 不同就看不到彼此** | ⭐ **端口不同**（`7400 + 250×domain_id`） |
| **跨网段连不上** | DDS 发现用**组播**，组播不跨路由器 |
| **大消息（点云）慢** | 走 UDP 要分片、要序列化 |

**⭐ FastDDS 端口规则：**
```
发现组播端口  = 7400 + 250 × ROS_DOMAIN_ID
用户单播端口  = 7410 + 250 × domain_id + 2 × participant_id
```

**⭐ 验证闭环：**
```
7400 = 0x1CE8
/proc/net/udp 第 589 行: 00000000:1CE8 ... inode 144111
ss -e 显示:              ino:144111              ← ✅ 对上
```

### 2.6 共享内存 IPC（对比网络）

| | **网络 socket** | **共享内存** |
|---|---|---|
| 数据拷贝 | ⭐ **需要拷贝**（用户↔内核↔网卡） | ⭐ **零拷贝**（直接映射） |
| 跨机 | ✅ 可以 | ❌ 不行 |
| 速度 | 慢（有协议栈开销） | ⭐ 快（内存带宽级） |
| 复杂度 | 简单 | 复杂（要同步） |

**⭐ ROS 2 的做法：**
```
同一台机器 → 可以用 FastDDS 的共享内存传输（零拷贝）
跨机器     → 必须走 UDP
    ↓
⭐ 这就是 composition（组件容器）能"零拷贝"的原理
```

---

## 三、brain 工程对照

### 3.1 雷达走 UDP

| 项 | brain 的实际情况 |
|---|---|
| 协议 | **UDP** |
| 设备 IP | `192.168.1.124` |
| 主机 IP | `192.168.1.101`（**硬编码在 `MID360_config.json`**） |
| 端口 | 设备 56100~56500 → 主机 **56101~56501** |
| 频率 | 10 Hz |

**⭐⭐ 为什么雷达用 UDP 不用 TCP：**
```
雷达是"一直往外喷点云"
    ↓
丢一两帧点云 → 下游 RANSAC 拟合不受影响（还有很多点在）
    ↓
但如果用 TCP，重传会造成延迟
    ↓
⭐ 实时系统里，"低延迟 + 可丢" 比 "可靠 + 高延迟" 重要
```

### 3.2 DDS 走 UDP（所有 ROS 2 通信）

| 项 | 值 |
|---|---|
| 实现 | **FastDDS**（`rmw_fastrtps_cpp`） |
| 发现端口 | `7400 + 250×domain_id` |
| brain 用的 domain | **`ROS_DOMAIN_ID=10`** → `7400 + 2500 = 9900` |
| 传输 | UDP 组播（发现）+ UDP 单播（数据） |

**⭐ 实测验证 brain 的 domain：**
```bash
# 在 brain 上
echo $ROS_DOMAIN_ID      # → 10
ss -ulpn | grep 9900     # → 应该能看到 DDS 端口
```

### 3.3 jarvis 走 HTTP/MQTT

| 服务 | 协议 | 端口 |
|---|---|---|
| jarvis（大脑 API） | HTTP | 8002 |
| MQTT（如果启用） | TCP | 1883 |

**⭐⭐ 对比：**
```
传感器（雷达/相机）→ UDP（实时数据流）
业务接口（jarvis）  → HTTP（请求-响应）
    ↓
⭐ 选型依据是"数据模式"，不是"哪个流行"
```

---

## 四、实验

### 实验 07.1 UDP 收发（基础对话）

**目的**：亲手跑通 UDP 通信。

**脚本**（本书配套 `udp_receiver.py` / `udp_sender.py`）：

**终端 A：**
```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/udp_receiver.py
```

**终端 B：**
```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/udp_sender.py
```

**终端 C（手动发包）：**
```bash
echo "NC-1" | nc -u -w1 127.0.0.1 56100
```

**实测输出：**
```
UDP 接收端已启动，监听 0.0.0.0:56100
  [统计] 累计 0 包, 速率 0.0 包/秒
  包#1     10 字节  来自 127.0.0.1:45218  内容=b'HELLO-0000'
  包#2     10 字节  来自 127.0.0.1:45218  内容=b'HELLO-0001'
  包#3     10 字节  来自 127.0.0.1:45218  内容=b'HELLO-0002'
  [统计] 累计 3 包, 速率 2.9 包/秒
  [统计] 累计 13 包, 速率 9.9 包/秒        ← ⭐ 接近 10 Hz
  ...
  [统计] 累计 51 包, 速率 0.8 包/秒        ← ⭐ nc 发的也收到了
```

**⭐⭐ 判据**：
- 能解释"为什么发送端停了，接收端还在等"（`recvfrom` 阻塞）
- 能解释"为什么 `nc` 也能发包"（UDP 无连接，任何程序都能发）

**⚠️ 注意 `python3 -u`**：不加 `-u` 时，输出到文件/管道是**块缓冲**，看不到实时输出。

---

### 实验 07.2 ⭐⭐ 解剖一个 socket（四视角）

**目的**：看清 socket 在内核里的样子。

**步骤**（保持接收端运行）：

```bash
# ① socket 列表
ss -ulpn | grep 56100

# ② 详细（含 inode）
ss -ulpn -e | grep 56100

# ③ 内核原始表
grep 'DB24' /proc/net/udp          # 56100 = 0xDB24

# ④ 进程的 fd 表
PID=$(pgrep -f udp_receiver | head -1)
ls -l /proc/$PID/fd/

# ⑤ 谁占着端口
lsof -i :56100
```

**实测输出：**
```
① UNCONN 0 0  0.0.0.0:56100  0.0.0.0:*  users:(("python3",pid=19844,fd=3))

② ... uid:1000 ino:165613 sk:1 cgroup:/user.slice/...

③ 137: 00000000:DB24 00000000:0000 07 ... 165613 ...

④ 3 -> socket:[165613]

⑤ python3 19844 ubuntu 3u IPv4 165613 0t0 UDP *:56100
```

**⭐⭐ 判据**：能画出"inode 165613 如何把四个视角串起来"。

---

### 实验 07.3 ⭐⭐⭐ 发现 DDS 的端口（彩蛋实验）

**目的**：亲眼看到"ROS 2 话题 = UDP socket"。

**步骤**：

```bash
# ① 找出 ros2-daemon 的 UDP 端口
ss -ulpn | grep ros2
# 或者
PID=$(pgrep -f ros2cli.daemon | head -1)
echo "ros2 daemon PID = $PID"
ss -ulpn | grep "$PID"

# ② 验证 7400 = 0x1CE8
python3 -c "print('7400 = 0x%04X' % 7400)"
grep '1CE8' /proc/net/udp

# ③ 看 domain_id 与端口的关系
echo "ROS_DOMAIN_ID = ${ROS_DOMAIN_ID:-0(默认)}"
```

**实测输出：**
```
0.0.0.0:7400    python3 pid=17050 fd=12   ← DDS 发现端口
0.0.0.0:7416    python3 pid=17050 fd=13
0.0.0.0:7417    python3 pid=17050 fd=15
192.168.40.138:35051   python3 pid=17050 fd=17
192.168.202.138:51476  python3 pid=17050 fd=18

7400 = 0x1CE8
589: 00000000:1CE8 00000000:0000 07 ... 144111 ...   ← ⭐ 对上
```

**⭐⭐ 判据**：能解释"为什么跨网段 ROS 2 节点发现不了"（组播不跨路由）。

---

### 实验 07.4 ⭐⭐ TCP vs UDP 实测（丢包数据）

**目的**：用数据理解"为什么雷达选 UDP"。

**脚本**（本书配套 `tcp_udp_compare.py`）：
```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/tcp_udp_compare.py
```

**实测输出（各发 1000 条 × 1KB）：**

| | **UDP** | **TCP** |
|---|---|---|
| 送达 | **714 / 1000（71.4%）** | **1000 / 1000（100%）** |
| **丢包率** | ⭐ **28.6%** | **0%** |
| 发送耗时 | 0.009 s | 0.006 s |
| **吞吐** | **0.31 MB/s** | **181.92 MB/s** |

**⭐⭐⭐ 两个关键结论：**

**① UDP 丢包是因为"突发 + 缓冲区有限"**

```
9 毫秒内猛发 1000 个包（1 MB）
    ↓
接收端来不及处理
    ↓
内核 UDP 缓冲区（默认 ~200KB）溢出
    ↓
⭐ 直接丢弃（UDP 就是这样设计的）
```

**② TCP 反而快 580 倍 —— 因为有流量控制**

```
TCP 会"限速"发送端，保证接收端跟得上
    ↓
结果：不丢包 + 吞吐更高（181 MB/s）
    ↓
⭐ 可靠性和吞吐量在这里不矛盾
```

**⭐⭐ 判据**：
- 能解释"为什么 UDP 丢了 28.6% 但雷达还是用 UDP"
- 能说出"突发流量"和"稳态流量"的区别

**⭐ 补一个缓解 UDP 丢包的方法：**
```python
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)  # 4MB 接收缓冲
```

---

## 五、练习

### 5.1 自测题

**① 判断题**：UDP 比 TCP 快，所以任何场景都该用 UDP。
<details><summary>答案</summary>
❌ 错。UDP 的优势是**低延迟**（不重传），不是"吞吐量高"。
实测 1000 包突发时，TCP 吞吐 181 MB/s，UDP 只有 0.31 MB/s 且丢 28.6%。
选型要看数据模式：实时流用 UDP，可靠传输用 TCP。
</details>

**② 简答题**：`/proc/net/udp` 里的 `00000000:DB24` 是什么？
<details><summary>答案</summary>
`00000000` = 地址 `0.0.0.0`（十六进制，网络字节序）
`DB24` = 端口 `0xDB24` = **56100**（十六进制）
`st=07` = TCP_CLOSE 状态（UDP 借用这个值表示"监听中"）
</details>

**③ 简答题**：为什么 `ROS_DOMAIN_ID` 不同就互相看不到？
<details><summary>答案</summary>
因为 DDS 的端口由 domain_id 计算：`7400 + 250 × domain_id`。
不同 domain 用不同端口和不同组播组，所以发现不了彼此。
</details>

**④ 简答题**：一个 UDP socket 在内核里怎么追踪它？
<details><summary>答案</summary>
靠 **inode 号**：
- 进程侧：`/proc/<pid>/fd/3 -> socket:[165613]`
- 内核侧：`/proc/net/udp` 里有 `inode 165613`
- 工具侧：`ss -e` 显示 `ino:165613`，`lsof` 也能看到
四条线索通过 inode 串起来。
</details>

**⑤ 简答题**：为什么 `python3 -u` 很重要？
<details><summary>答案</summary>
Python 的 `print()` 输出到**终端**是行缓冲（每行刷新），
输出到**文件/管道**是**块缓冲**（攒满 4KB 才刷）。
做实验时如果重定向输出，不加 `-u` 就看不到实时日志。
⚠️ 这在 systemd 服务里也会踩到（stdout 被重定向到 journald）。
</details>

### 5.2 动手题

**①** 用 `ss` 找出系统里所有监听 UDP 的进程，并说明它们各自是什么服务。
<details><summary>提示</summary>
```bash
ss -ulpn
# 常见：
#   5353  = mDNS（avahi）
#   68    = DHCP 客户端
#   53    = DNS（systemd-resolved）
#   7400+ = DDS
```
</details>

**②** ⭐ 修改 `udp_receiver.py`，把接收缓冲区加大到 4MB，重做实验 07.4，看丢包率变化。
<details><summary>提示</summary>
```python
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
```
⭐ 注意：内核有上限（`/proc/sys/net/core/rmem_max`），可以用 `sysctl` 调。
</details>

**③** 用 `nc` 做一次"UDP 端口扫描"，找出 56100~56110 里哪些端口有服务在听。
<details><summary>提示</summary>
```bash
for p in $(seq 56100 56110); do
  if ss -ulpn | grep -q ":$p "; then echo "端口 $p 有人在听"; fi
done
```
</details>

---

## 六、小结

1. **socket = 通信端点的文件描述符**，和文件同一套抽象
2. **UDP**：无连接、不可靠、**低延迟**、有边界 → 实时数据流
3. **TCP**：连接、可靠、高延迟、字节流 → 文件/请求响应
4. **⭐ socket 的四个视角靠 inode 串起来**：`/proc/<pid>/fd` / `/proc/net/udp` / `ss -e` / `lsof`
5. **`/proc/net/udp` 的坑**：十六进制 + 网络字节序（`0xDB24 = 56100`）
6. **⭐⭐⭐ ROS 2 的 DDS 底层就是 UDP socket**：`7400 + 250×domain_id`
7. **⭐⭐ 实测 UDP 突发丢包 28.6%**，TCP 零丢包且吞吐高 580 倍 —— 但雷达仍选 UDP（要低延迟）
8. **缓解 UDP 丢包**：加大 `SO_RCVBUF`、接收端处理要快
9. **`python3 -u`** 关闭缓冲，否则重定向时看不到实时输出