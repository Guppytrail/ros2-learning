# 第 07 章 网络与 IPC

> 篇：第 1 篇 Linux 与运行时｜前置：第 06 章
> brain 对应：Livox 雷达 UDP（56100~56500）、DDS（FastDDS，端口 7400+）、jarvis（HTTP/MQTT）

## 一、学习目标

- [ ] 说清 *socket* 的本质，以及 UDP 与 TCP 的差异来源
- [ ] 从 `/proc/net/udp`、`ss`、`lsof`、`/proc/<pid>/fd` 四个视角观察同一个 *socket*
- [ ] 说明 ROS 2 的 *DDS* 底层就是 UDP *socket*
- [ ] 读懂 `/proc/net/udp` 中的十六进制网络字节序端口
- [ ] 以实测数据解释雷达为何采用 UDP 而非 TCP

---

## 二、概念

### 2.1 socket 的本质

**socket 是通信端点在进程侧的句柄，其形式是一个文件描述符，因此网络通信与文件读写在接口层统一。**

UDP *socket* 的最小使用序列如下：

```python
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # UDP
s.bind(("0.0.0.0", 56100))                             # 绑定到端口
data, addr = s.recvfrom(65535)                         # 阻塞收包
```

与普通文件一致，该对象持有文件描述符，可执行读、写、关闭操作：

```python
s.fileno()   # 返回文件描述符（例如 3）
```

**因此网络通信在 Linux 中与文件读写共用同一套抽象：既可用 `read` / `write` / `close` 处理，也可用 `sendto` / `recvfrom` 等 *socket* 专属系统调用。**

> 注：`/proc/<pid>/fd` 中 *socket* 对应的条目形如 `socket:[165613]`，方括号内的数字是 *inode* 号，其用途见 2.3 节。

### 2.2 UDP 与 TCP

两类传输层协议的差异见表 7-1。

**表 7-1　UDP 与 TCP 的差异**

| 维度 | UDP | TCP |
|---|---|---|
| 连接 | 无连接 | 三次握手 |
| 可靠性 | 不保证送达 | 保证（重传） |
| 顺序 | 不保证 | 保证 |
| 延迟 | 低（不重传） | 高（重传阻塞） |
| 消息边界 | 有（一次一个包） | 字节流（需上层分包） |
| 典型适用 | 实时数据流（雷达、视频、语音） | 文件传输、请求响应 |

选型判据只有一条：丢包能否容忍，延迟是否构成约束。据此可分三步判定：

1. 若数据丢失会破坏结果（文件、命令、配置），选择 TCP。
2. 若丢失可容忍但延迟构成约束（点云、视频、音频），选择 UDP。
3. 据此，雷达、相机流、语音采用 UDP；HTTP、SSH、文件传输采用 TCP。

**结论：协议选型的依据是数据模式，而非两种协议的性能优劣。**

### 2.3 socket 的四个观察视角

同一个 UDP *socket* 可从四个层面观察，见表 7-2。

**表 7-2　同一 socket 的四个观察视角**

| 视角 | 命令 | 观察内容 |
|---|---|---|
| *socket* 列表 | `ss -ulpn` | `0.0.0.0:56100` 及 pid / fd |
| 内核详细信息 | `ss -ulpn -e` | 追加 `ino:165613`、`cgroup:...` |
| 内核原始表 | `/proc/net/udp` | `00000000:DB24 ... inode 165613` |
| 进程描述符表 | `ls -l /proc/<pid>/fd` | `3 -> socket:[165613]` |

**四个视角由同一个 *inode* 号串联，这是判定 *socket* 归属的统一线索**，见图 7-1。

图 7-1　*inode* 号对四个观察视角的串联

```
socket() 系统调用
  → 内核创建 socket 对象，分配 inode 165613
  → /proc/<pid>/fd/3    显示 socket:[165613]
  → /proc/net/udp       记录 inode 165613
  → ss -e               显示 ino:165613
  → lsof                显示 inode 165613
```

**结论：判定某端口属于哪个进程，无需依赖单一工具，沿 *inode* 号逆查即可完成。**

### 2.4 /proc/net/udp 的字段陷阱

实测输出：

```
sl local_address rem_address st tx_queue rx_queue ... uid timeout inode
137: 00000000:DB24 00000000:0000 07 ... 1000 0 165613
```

三个易错点见表 7-3。

**表 7-3　/proc/net/udp 的三个易错点**

| 易错点 | 说明 |
|---|---|
| 地址为十六进制 | `00000000` 即 `0.0.0.0` |
| 端口为十六进制 | `DB24` 即 `0xDB24`，等于 56100 |
| 字节序为网络序（大端） | 字段本身按主机字节序显示，容易误读 |

端口换算示例如下：

```python
56100 = 0xDB24    # 雷达数据端口
7400  = 0x1CE8    # DDS 发现端口
```

`st`（状态）字段需另行解读：UDP 无连接，其取值 `07` 对应 `TCP_CLOSE`，此处借以表示"监听中"。

**结论：`/proc/net/udp` 中的端口必须按十六进制读取，按十进制直接比对必然出错。**

### 2.5 ROS 2 的 DDS 即 UDP socket

实测 `ss -ulpn` 输出：

```
0.0.0.0:7400            python3 pid=17050 fd=12   ← ros2-daemon
0.0.0.0:7416            python3 pid=17050 fd=13
0.0.0.0:7417            python3 pid=17050 fd=15
192.168.40.138:35051    python3 pid=17050 fd=17
```

PID 17050 的进程身份为：

```
/usr/bin/python3 -c from ros2cli.daemon.daemonize import main;
    main() --name ros2-daemon --ros-domain-id 0 --rmw-implementation rmw_fastrtps_cpp
```

**结论：ROS 2 的"话题（*topic*）"是抽象接口，*DDS* 的 UDP *socket* 是其在操作系统中的实体。** `/camera/color/image_raw` 上的图像数据，物理上经由 `7400`、`7416` 等 UDP 端口收发。

该事实可解释三个常见现象，见表 7-4。

**表 7-4　由 DDS 端口机制解释的三个现象**

| 现象 | 原因 |
|---|---|
| `ROS_DOMAIN_ID` 不同即互不可见 | 端口不同（`7400 + 250 × domain_id`） |
| 跨网段无法连接 | *DDS* 发现依赖组播，组播不跨路由器 |
| 大消息（点云）传输慢 | 经 UDP 需分片并序列化 |

*FastDDS* 的端口规则为：

```
发现组播端口 = 7400 + 250 × ROS_DOMAIN_ID
用户单播端口 = 7410 + 250 × domain_id + 2 × participant_id
```

验证闭环如下：

1. `7400 = 0x1CE8`。
2. `/proc/net/udp` 第 589 行为 `00000000:1CE8 ... inode 144111`。
3. `ss -e` 显示 `ino:144111`，与上一步一致。

**结论：DDS 的抽象话题与内核 UDP *socket* 之间存在可通过端口号与 *inode* 号逐级核对的确定映射。**

### 2.6 共享内存 IPC

网络 *socket* 与共享内存的对比见表 7-5。

**表 7-5　网络 socket 与共享内存 IPC 的对比**

| 维度 | 网络 socket | 共享内存 |
|---|---|---|
| 数据拷贝 | 需要拷贝（用户 ↔ 内核 ↔ 网卡） | *zero-copy*（直接映射） |
| 跨机能力 | 可以 | 不行 |
| 速度 | 慢（存在协议栈开销） | 快（内存带宽级） |
| 复杂度 | 简单 | 复杂（需处理同步） |

ROS 2 的做法是按部署形态分流：

1. 同一台机器内部，可启用 *FastDDS* 的共享内存传输，实现 *zero-copy*。
2. 跨机器通信，必须回退到 UDP。
3. 这正是 *composition*（组件容器）能够实现 *zero-copy* 的原理。

**结论：传输介质的选择由部署形态决定，同机用共享内存，跨机用 UDP。**

---

## 三、brain 工程对照

### 3.1 雷达使用 UDP

brain 雷达的网络参数见表 7-6。

**表 7-6　brain 雷达的网络参数**

| 项 | brain 实际情况 |
|---|---|
| 协议 | UDP |
| 设备 IP | `192.168.1.124` |
| 主机 IP | `192.168.1.101`（硬编码于 `MID360_config.json`） |
| 端口 | 设备 56100~56500，主机 56101~56501 |
| 频率 | 10 Hz |

雷达不以 TCP 传输，其推理链条如下：

1. 雷达以固定频率持续输出点云，属于单向数据流。
2. 丢失一两帧点云时，下游 RANSAC 拟合仍可完成，剩余点数量充足。
3. 若改用 TCP，重传将引入延迟并阻塞后续数据。
4. 在实时系统中，"低延迟且可丢"的收益高于"可靠但高延迟"。

**结论：雷达的协议选择由数据的可容忍丢失特性决定，而非由可靠性指标决定。**

### 3.2 DDS 使用 UDP

brain 的 *DDS* 配置见表 7-7。

**表 7-7　brain 的 DDS 配置**

| 项 | 值 |
|---|---|
| 实现 | *FastDDS*（`rmw_fastrtps_cpp`） |
| 发现端口 | `7400 + 250 × domain_id` |
| brain 使用的 domain | `ROS_DOMAIN_ID=10`，即 `7400 + 2500 = 9900` |
| 传输方式 | UDP 组播（发现）+ UDP 单播（数据） |

在 brain 上的实测验证：

```bash
# 在 brain 上
echo $ROS_DOMAIN_ID        # → 10
ss -ulpn | grep 9900       # 应能看到 DDS 端口
```

**结论：brain 的 domain 10 对应发现端口 9900，其 DDS 通信仍是一组 UDP *socket*，与 2.5 节的通用规则一致。**

### 3.3 jarvis 使用 HTTP/MQTT

jarvis 涉及的协议与端口见表 7-8。

**表 7-8　jarvis 的协议与端口**

| 服务 | 协议 | 端口 |
|---|---|---|
| jarvis（大脑 API） | HTTP | 8002 |
| MQTT（若启用） | TCP | 1883 |

三类组件的选型对照如下：

1. 传感器（雷达、相机）使用 UDP，对应实时数据流。
2. 业务接口（jarvis）使用 HTTP，对应请求-响应模型。
3. 选型依据是数据模式，与协议是否流行无关。

**结论：同一系统内并存多种协议属正常设计，其依据是各组件的通信模式。**

---

## 四、实验

### 实验 07.1　UDP 收发

**目的**：跑通一对 UDP 收发端点。

**脚本**：本书配套 `udp_receiver.py` / `udp_sender.py`。

**终端 A（接收端）**：

```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/udp_receiver.py
```

**终端 B（发送端）**：

```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/udp_sender.py
```

**终端 C（手动发包）**：

```bash
echo "NC-1" | nc -u -w1 127.0.0.1 56100
```

实测输出：

```
UDP 接收端已启动，监听 0.0.0.0:56100
  [统计] 累计 0 包, 速率 0.0 包/秒
  包#1 10 字节 来自 127.0.0.1:45218 内容=b'HELLO-0000'
  包#2 10 字节 来自 127.0.0.1:45218 内容=b'HELLO-0001'
  包#3 10 字节 来自 127.0.0.1:45218 内容=b'HELLO-0002'
  [统计] 累计 3 包, 速率 2.9 包/秒
  [统计] 累计 13 包, 速率 9.9 包/秒 ← 接近 10 Hz
  ...
 [统计] 累计 51 包, 速率 0.8 包/秒  ← nc 发出的包亦已收到
```

**判据**：
- 能解释发送端停止后接收端仍处于等待状态的原因（`recvfrom` 阻塞）。
- 能解释 `nc` 亦可发包的原因（UDP 无连接，任意程序均可发送）。

> 注意：`python3 -u` 不可省略。不加 `-u` 时，输出至文件或管道为块缓冲，实时输出不可见。

---

### 实验 07.2　解剖一个 socket（四视角）

**目的**：观察 *socket* 在内核中的四个侧面。

**步骤**（保持接收端运行）：

```bash
# ① socket 列表
ss -ulpn | grep 56100

# ② 详细信息（含 inode）
ss -ulpn -e | grep 56100

# ③ 内核原始表
grep 'DB24' /proc/net/udp      # 56100 = 0xDB24

# ④ 进程描述符表
PID=$(pgrep -f udp_receiver | head -1)
ls -l /proc/$PID/fd/

# ⑤ 端口占用者
lsof -i :56100
```

实测输出：

```
① UNCONN 0 0 0.0.0.0:56100 0.0.0.0:* users:(("python3",pid=19844,fd=3))

② ... uid:1000 ino:165613 sk:1 cgroup:/user.slice/...

③ 137: 00000000:DB24 00000000:0000 07 ... 165613 ...

④ 3 -> socket:[165613]

⑤ python3 19844 ubuntu 3u IPv4 165613 0t0 UDP *:56100
```

**判据**：能画出 *inode* 165613 串联四个视角的关系图。

---

### 实验 07.3　定位 DDS 端口

**目的**：验证"ROS 2 话题即 UDP *socket*"。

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

# ③ 观察 domain_id 与端口的关系
echo "ROS_DOMAIN_ID = ${ROS_DOMAIN_ID:-0(默认)}"
```

实测输出：

```
0.0.0.0:7400            python3 pid=17050 fd=12   ← DDS 发现端口
0.0.0.0:7416            python3 pid=17050 fd=13
0.0.0.0:7417            python3 pid=17050 fd=15
192.168.40.138:35051    python3 pid=17050 fd=17
192.168.202.138:51476   python3 pid=17050 fd=18

7400 = 0x1CE8
589: 00000000:1CE8 00000000:0000 07 ... 144111 ...   ← 与 ss 输出一致
```

**判据**：能解释跨网段 ROS 2 节点无法互相发现的原因（组播不跨路由器）。

本项目实际运行在 `ROS_DOMAIN_ID=42`，端口由公式直接算出并可验证（图 7-1 与 表 7-10）。

**图 7-1　DDS 端口分配：一个域 ID 对应一个固定的 250 端口块**

![图 7-1　DDS 端口段与实测验证](../img/ch07_dds_ports.png)

**表 7-10　本项目实测的 DDS 端口（`ROS_DOMAIN_ID=42`）**

| 用途 | 计算式 | 计算值 | 实测 |
|---|---|---|---|
| discovery 组播 | `7400 + 250×domain` | **17900** | **17900** ✅ |
| discovery 单播 | 上值 +1 | 17901 | 17901 |
| user traffic | `7400 + 250×domain + 10 + 2×pid` | 17910、17912… | 17912–17915 |

**实测端口 17900 与公式 `7400 + 250 × 42 = 17900` 完全一致。**

这说明 `ROS_DOMAIN_ID` 不是逻辑标签，而是**直接决定端口段**：
不同域的节点占用不重叠的端口区间，因此天然隔离；但反过来，
**域 ID 冲突会导致端口冲突**，多机部署时必须统一规划。

> 注：本项目把相机链放在域 42、brain 放在域 10（对应端口 9900–10149），
> 正是为了让两套系统同时在线调试时互不串台。

---

### 实验 07.4　TCP 与 UDP 的丢包对比

**目的**：以定量数据说明雷达选择 UDP 的依据。

**脚本**：本书配套 `tcp_udp_compare.py`。

```bash
python3 -u ~/mini_robot/learn_markdown/实验脚本/第07章_网络与IPC/tcp_udp_compare.py
```

**实测输出**（两端各发送 1000 条 × 1 KB）见表 7-9。

**表 7-9　UDP 与 TCP 的突发传输实测结果**

| 指标 | UDP | TCP |
|---|---|---|
| 送达 | 714 / 1000（71.4%） | 1000 / 1000（100%） |
| 丢包率 | 28.6% | 0% |
| 发送耗时 | 0.009 s | 0.006 s |
| 吞吐 | 0.31 MB/s | 181.92 MB/s |

由上表可得两条结论。

**① UDP 丢包源于突发流量与缓冲区上限。**

1. 9 毫秒内发送 1000 个包，共 1 MB。
2. 接收端处理速度不足。
3. 内核 UDP 缓冲区（默认约 200 KB）溢出。
4. 溢出部分被直接丢弃，此为 UDP 的设计行为。

**② TCP 吞吐高出约 580 倍，原因在于流量控制。**

1. TCP 对发送端限速，使接收端始终跟得上。
2. 结果是不丢包且吞吐更高（181 MB/s）。
3. 在该场景下，可靠性与吞吐量并不矛盾。

**判据**：
- 能解释 UDP 丢弃 28.6% 的情况下雷达仍选用 UDP 的原因。
- 能区分突发流量与稳态流量。

缓解 UDP 丢包的一种方法是增大接收缓冲区：

```python
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)   # 4 MB 接收缓冲
```

**结论：UDP 的可靠性缺口可通过增大接收缓冲区与提高接收端处理速度部分弥补。**

---

## 五、练习

### 5.1 自测题

**① 判断**：UDP 比 TCP 快，因此任何场景都应使用 UDP。

<details><summary>答案</summary>

错误。UDP 的优势是低延迟（不重传），而非吞吐量高。实测 1000 包突发时，TCP 吞吐 181 MB/s，UDP 仅 0.31 MB/s 且丢包 28.6%。选型取决于数据模式：实时流用 UDP，可靠传输用 TCP。

</details>

**② 简答**：`/proc/net/udp` 中的 `00000000:DB24` 表示什么？

<details><summary>答案</summary>

`00000000` 为地址 `0.0.0.0`（十六进制，网络字节序）；`DB24` 为端口 `0xDB24`，即 56100；`st=07` 对应 `TCP_CLOSE`，UDP 借用该值表示"监听中"。

</details>

**③ 简答**：为何 `ROS_DOMAIN_ID` 不同即互相不可见？

<details><summary>答案</summary>

因为 *DDS* 的端口由 domain_id 计算：`7400 + 250 × domain_id`。不同 domain 使用不同端口与不同组播组，因而无法发现彼此。

</details>

**④ 简答**：内核中如何追踪一个 UDP *socket*？

<details><summary>答案</summary>

依靠 *inode* 号：进程侧为 `/proc/<pid>/fd/3 -> socket:[165613]`；内核侧 `/proc/net/udp` 记录 `inode 165613`；工具侧 `ss -e` 显示 `ino:165613`，`lsof` 亦可见同一编号。四条线索由 *inode* 串联。

</details>

**⑤ 简答**：`python3 -u` 为何必要？

<details><summary>答案</summary>

Python 的 `print()` 输出至终端为行缓冲（每行刷新），输出至文件或管道为块缓冲（累计约 4 KB 才刷新）。实验若重定向输出，不加 `-u` 则看不到实时日志。

> 注意：systemd 服务同样会遇到该问题（stdout 被重定向至 journald）。

</details>

### 5.2 动手题

**①** 用 `ss` 列出系统中所有监听 UDP 的进程，并说明各自对应的服务。

<details><summary>提示</summary>

```bash
ss -ulpn
# 常见端口：
# 5353 = mDNS（avahi）
# 68   = DHCP 客户端
# 53   = DNS（systemd-resolved）
# 7400+ = DDS
```

</details>

**②** 修改 `udp_receiver.py`，将接收缓冲区增至 4 MB，重做实验 07.4，观察丢包率变化。

<details><summary>提示</summary>

```python
s.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 4 * 1024 * 1024)
```

> 注：内核对该取值设有上限（`/proc/sys/net/core/rmem_max`），可用 `sysctl` 调整。

</details>

**③** 以 `nc` 对 56100~56110 端口段做一次 UDP 探测，找出正在监听的端口。

<details><summary>提示</summary>

```bash
for p in $(seq 56100 56110); do
  if ss -ulpn | grep -q ":$p "; then echo "端口 $p 有人在听"; fi
done
```

> 注：UDP 无连接，探测不存在握手确认，判定依据仅为端口是否处于监听状态。

</details>

---

## 六、小结

1. *socket* 是通信端点的文件描述符，与普通文件共用同一套抽象。
2. UDP 无连接、不保证可靠、低延迟、保留消息边界，适用于实时数据流。
3. TCP 面向连接、保证可靠、延迟较高、为字节流，适用于文件传输与请求响应。
4. *socket* 的四个视角由 *inode* 号串联：`/proc/<pid>/fd`、`/proc/net/udp`、`ss -e`、`lsof`。
5. `/proc/net/udp` 的地址与端口均为十六进制（`0xDB24 = 56100`），字节序为网络序。
6. ROS 2 的 *DDS* 底层即 UDP *socket*，发现端口为 `7400 + 250 × domain_id`。
7. 实测 UDP 突发丢包 28.6%，TCP 零丢包且吞吐高出约 580 倍；雷达仍选 UDP，因其要求低延迟。
8. 缓解 UDP 丢包的手段：增大 `SO_RCVBUF`、提高接收端处理速度。
9. `python3 -u` 关闭输出缓冲，否则重定向时无实时输出。
