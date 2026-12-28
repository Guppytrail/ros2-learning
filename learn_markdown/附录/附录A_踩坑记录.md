# 附录 A 踩坑记录

> 全部是实操中**真实踩过**的坑。持续累积。

---

## A.1 heredoc 的结束标记被写进文件

### 现象
```
File "camera_publisher.py", line 28, in <module>
    PYEOF
NameError: name 'PYEOF' is not defined
```

### 原因
```bash
cat > file << 'PYEOF'
    内容...
PYEOF        ← 必须【单独一行】+【行首无空格】+【后面有换行】
```
**三条有一条不满足 → 标记被当成内容。最常见：粘贴最后一行时没带回车。**

### 修复
```bash
sed -i '/^PYEOF$/d' <文件>
python3 -m py_compile <文件> && echo "✅ 语法正确"
```

### ⭐ 错误信息读法
```
NameError: name 'XXX' is not defined
  且 XXX 长得像标记符（PYEOF / EOF / END）
  → 立刻怀疑 heredoc / 引号没闭合
```

---

## A.2 以为 `pkg create` 生成了 build/install/log

### 现象
只跑 `ros2 pkg create`，却看到 `build/ install/ log/` 出现。

### 真相：用 stat 看时间戳
```bash
stat -c '%y  %n' ~/mini_robot/30_ros_ws/src ~/mini_robot/30_ros_ws/build ~/mini_robot/30_ros_ws/install
```
```
17:15:32  src       ← pkg create
17:14:18  build     ← ⭐ 更早的空编译
```

### ⭐ 职责边界
| 命令 | 只动 |
|---|---|
| `ros2 pkg create` | **只创建 `src/<包名>/`** |
| `colcon build` | **只创建/更新 `build/install/log`** |

### ⭐⭐ 方法论
**判断"谁产生了什么"，看时间戳 + 日志 + 缓存，不要靠记忆。**

**三条交叉验证的例子：**
| 检查 | 结果 | 推出 |
|---|---|---|
| `ls ~/mini_robot/30_ros_ws` | 只有 src | 编译没执行过（0 包也建目录） |
| `~/.colcon` 不存在 | 无缓存 | 从未成功构建 |
| `command -v colcon` | 有 | 不是"命令找不到" |

**→ 唯一结论：命令没跑。**

---

## A.3 `colcon` 不需要 source，`ros2` 需要

| 命令 | 位置 | 要 source |
|---|---|---|
| `ros2` | `/opt/ros/humble/bin/` | ✅ 必须 |
| **`colcon`** | **`/usr/bin/`**（apt 独立装） | ❌ 不需要 |

---

## A.4 VS Code Remote-SSH 首次连接卡在下载

### 现象
`~/.vscode-server` 只有几 MB，日志显示 `Downloading Visual Studio Code server`。

### 实测速度
| 位置 | 速度 | 184.9 MB |
|---|---|---|
| **VM（走 NAT）** | **0.05 MB/s** | **~48 分钟** |
| **Windows 直连** | **1.99 MB/s** | **~1.5 分钟** |

**⭐ 差 40 倍。**

### 解决
```json
// VS Code settings.json
"remote.SSH.localServerDownload": "always"
```
**然后 `Remote-SSH: Kill VS Code Server on Host` 清掉半成品，重连。**

### 下载 URL 格式（注意冒号）
```
https://update.code.visualstudio.com/commit:<hash>/server-linux-x64/stable
                                            ↑ 是【冒号】不是斜杠
```

---

## A.5 空工作区编译也是"成功"

```
Summary: 0 packages finished [0.21s]     ← 退出码 0，但什么也没编
```
**⭐ 但仍会创建 build/install/log。验证要看 `install/<包名>/` 是否存在。**

---

## A.6 改 Python 代码忘了重新 build

### 原因
```
ros2 run 执行 install/ 里的副本
你改的是 src/ 里的源文件
    ↓ ⚠️ 不同步
    ↓ 必须重新 colcon build
```

### 解决
```bash
colcon build --packages-select mini_camera
# 或（推荐）：改码免重编
colcon build --packages-select mini_camera --symlink-install
```

---

# 诊断工具箱

## ① 判断"谁产生了什么"
```bash
stat -c '%y  %n' <目标>
```

## ② 判断"编译真的跑了吗"
```bash
ls ~/.colcon                              # 有缓存 = 编译过
cat ~/mini_robot/30_ros_ws/log/latest_build/events.log | tail -20
ls ~/mini_robot/30_ros_ws/install/<包名> 2>/dev/null
```

## ③ 判断"节点活着吗"
```bash
ros2 node list
ros2 node info /<节点>
ps aux | grep <进程名>
```

## ④ 判断"话题有数据吗"
```bash
ros2 topic list
ros2 topic info <话题>       # Publisher / Subscription count
ros2 topic hz <话题>
ros2 topic echo <话题> --once
```

## ⑤ 判断"Python 语法对不对"（不运行）
```bash
python3 -m py_compile <文件>
```

## ⑥ 清理环境
```bash
pkill -f camera_publisher
cd ~/mini_robot/30_ros_ws && rm -rf build install log
```

---

## A.7 ⭐⭐ `set -u` 打断 `source setup.bash`

### 现象
```bash
$ ./build_ws.sh
/opt/ros/humble/setup.bash: line 8: AMENT_TRACE_SETUP_FILES: unbound variable
```

### 原因
脚本里 `set -euo pipefail` 的 `-u`（未定义变量即报错），
而 ROS 的 `setup.bash` 内部引用了通常未定义的 `AMENT_TRACE_SETUP_FILES`。

### 修复
```bash
set +u                                  # ⭐ 先关 -u
source /opt/ros/humble/setup.bash
set -u                                  # ⭐ 再恢复
```

### ⭐ 教训
**任何在 `set -euo pipefail` 脚本里 source ROS 环境的地方，都要用 `set +u` 包起来。**
brain 的 `50_scripts/build_ws.sh` 里就有这对 `set +u` / `set -u`。

---

---

## A.8 ⭐⭐⭐ rclpy 收到 Ctrl+C 抛的是 `ExternalShutdownException`

### 现象
```python
try:
    rclpy.spin(node)
except KeyboardInterrupt:      # 只捕获这个
    pass
```

**Ctrl+C 退出时日志刷 Traceback：**
```
Traceback (most recent call last):
  File ".../camera_publisher.py", line 68, in main
    rclpy.spin(node)
rclpy.executors.ExternalShutdownException
```

### 原因
**ROS 2 的 rclpy 自己接管了 SIGINT：
终端 Ctrl+C / `kill -INT` 到达后，rclpy 抛出 `ExternalShutdownException`，
而不是 Python 默认的 `KeyboardInterrupt`。**

### 修复
```python
from rclpy.executors import ExternalShutdownException

try:
    rclpy.spin(node)
except (KeyboardInterrupt, ExternalShutdownException):   # ⭐ 两个都捕获
    pass
finally:
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
```

### ⭐ 证据
**brain 工程里 `ExternalShutdownException` 出现 **75 处**（8+ 个文件）。
标准写法就是 `except (KeyboardInterrupt, ExternalShutdownException):`。**

### 影响
- 不处理 → 每次退出都刷 Traceback、退出码非 0、systemd 记为失败
- 处理了 → 干净退出，systemd 认为是"正常停止"

---

---

## A.9 ⭐⭐ `echo >>` 会拼接到最后一行 / `sed -i` 会误删

### 现象（我在做对照实验时踩的）

```bash
# ① 文件末尾没有换行符
$ echo '# 测试注释' >> camera_publisher.py

# ② 结果：注释拼到了 main() 同一行！
if __name__ == '__main__':
    main()# 测试注释        ← ⚠️ 粘在一起了

# ③ 然后清理时
$ sed -i '/测试注释/d' camera_publisher.py
# ⚠️ 删整行 → 把 main() 也删了！

# ④ 结果语法坏了
IndentationError: expected an indented block after 'if' statement
```

### 原因
| 操作 | 坑 |
|---|---|
| `echo ... >> file` | 文件末尾无 `
` 时，会**拼接到最后一行末尾** |
| `sed -i '/pattern/d'` | 删除**整行**，不管这行还有什么代码 |

### ✅ 安全做法
```bash
# ① 追加前先确保换行
echo "" >> file && echo "# 注释" >> file

# ② 或直接用 Python（最安全）
python3 -c "open('file','a').write('\n# 注释\n')"

# ③ 改代码用 nano/vim，别用 sed
nano file
```

### ⭐ 教训
**`sed -i` 是"手术刀"级别操作 —— 改代码前先 `cp file file.bak`。**

---

---

## A.10 ⭐⭐ `VAR=value source script` 不生效

### 现象
```bash
$ ROS_DOMAIN_ID=88 source setup_env.sh
$ echo $ROS_DOMAIN_ID
                          # ⭐ 空了！不是 88
```

### 原因
**POSIX 规定：`VAR=value command` 的临时变量赋值**只对外部命令生效**，
对 `source` / `export` / `cd` 这类 **shell 内建命令无效**。**

### 正确做法
```bash
export ROS_DOMAIN_ID=88      # ⭐ 先 export
source setup_env.sh
# → ROS_DOMAIN_ID=88 ✅
```

---

## A.11 ⭐⭐ 定时器回调里的 shutdown 竞态

### 现象
**Ctrl+C 关闭节点，偶发 Traceback：**
```
File ".../camera_publisher.py", line 47, in tick
    self.pub.publish(msg)
rclpy._rclpy_pybind11.InvalidHandle
```

### 原因
**shutdown 开始后，队列里的定时器回调还会被执行一次，
此时 `publish()` 的上下文已失效。**

**⭐ 偶发（取决于 Ctrl+C 时机），很容易被忽略。**

### 修复
```python
def tick(self):
    if not rclpy.ok():      # ⭐ 防御
        return
    ...
```

### ⭐ 证据
**brain 里 `rclpy.ok()` 出现 **122 处** —— 到处防御。**

---

---

## A.12 ⭐ `--clean` 后的 "path doesn't exist" 警告

### 现象
```bash
$ ./build_ws.sh --clean
>>> 清理后重建
WARNING: The path '/home/ubuntu/mini_robot/30_ros_ws/install/mini_camera'
         in the environment variable AMENT_PREFIX_PATH doesn't exist
```

### 原因
`rm -rf install/` 删了目录，但**当前 shell 的环境变量里还记着旧路径**。
`source setup_env.sh` 只在文件存在时才 source，**不会移除已有条目**。

### 修复
**rm 之后，把指向本工作区的路径从这些变量里摘掉：**

```bash
drop_ws_paths() {
    local var="$1"
    local cur="${!var:-}"
    [ -z "$cur" ] && return 0
    local filtered
    filtered=$(printf '%s\n' "$cur" | tr ':' '\n' | grep -v "^${MINI_WS}/" | paste -sd ':' - || true)
    export "$var"="$filtered"
}

drop_ws_paths AMENT_PREFIX_PATH
drop_ws_paths CMAKE_PREFIX_PATH
drop_ws_paths LD_LIBRARY_PATH
drop_ws_paths PYTHONPATH
drop_ws_paths COLCON_PREFIX_PATH
```

### ⭐ 关键点
- `${!var}` = bash 间接引用（用变量名取值）
- `paste -sd ':' -` = 多行合并成冒号分隔
- `grep -v ... || true` = 无匹配时 `grep` 返回 1，`pipefail` 下会让脚本退出

---

---

## A.13 ⭐⭐⭐ VMware 虚拟机的 USB 只有 1.1（D435i 插上不识别）

### 现象
**RealSense D435i 插到电脑上，Windows 设备管理器看不到，VM 里 `lsusb` 也看不到。**

### 原因
**VM 的 `.vmx` 配置里 `usb_xhci.present = "FALSE"` → 只有 USB 1.1（12 Mbps）控制器。**

```
$ lsusb -t
Bus 01: uhci_hcd/2p, 12M      ← ⚠️ 只有 USB 1.1
```

**D435i 需要 USB 3.0（5 Gbps），12 Mbps 完全不够。**

### 修复
**关闭 VM，改 `.vmx`：**
```ini
usb_xhci.present = "TRUE"
```

**重启后：**
```
$ lsusb -t
Bus 03: xhci_hcd/4p, 10000M   ← ⭐ USB 3.1
Bus 02: xhci_hcd/4p, 480M     ← USB 2.0
```

### ⭐ 教训
**VMware 默认不开 USB 3.0。要用 USB 摄像头/高速设备必须手动开。**

---

## A.14 ⭐⭐ `uvcvideo` 模块不存在（UVC 摄像头全不认）

### 现象
```bash
$ sudo modprobe uvcvideo
modprobe: FATAL: Module uvcvideo not found in directory /lib/modules/5.15.0-208-generic
```

**没有 `uvcvideo` 就没有 `/dev/video*`，任何 UVC 摄像头都用不了。**

### 原因
**Ubuntu 的 UVC 驱动在 `linux-modules-extra` 包里，默认可能没装。**

```bash
$ dpkg -l | grep linux-modules
ii  linux-modules-5.15.0-208-generic          ← 只有基础模块
（没有 linux-modules-extra）
```

### 修复
```bash
sudo apt install -y linux-modules-extra-$(uname -r)
sudo modprobe uvcvideo
```

**验证：**
```bash
$ lsmod | grep uvc
uvcvideo              118784  0
videobuf2_vmalloc      20480  1 uvcvideo
videodev              258048  3 ...
```

### ⭐ 教训
**`linux-modules-5.15.0-xxx` 和 `linux-modules-extra-5.15.0-xxx` 是两个包。
摄像头、WiFi、蓝牙等驱动常在 extra 里。**

---

## A.15 ⭐⭐ USB autosuspend 导致设备自动断开

### 现象
**相机插上后工作几十秒，突然断开：**
```
[224.7] usb 3-1: new SuperSpeed USB device number 2 using xhci_hcd
[269.3] usb 3-1: USB disconnect, device number 2    ← ⚠️ 45 秒后断开
```

### 原因
**Linux USB 自动挂起省电机制：**
```bash
$ cat /sys/module/usbcore/parameters/autosuspend
2          # 2 秒无活动就挂起
```

### 修复（临时）
```bash
sudo sh -c 'echo -1 > /sys/module/usbcore/parameters/autosuspend'
```

### 修复（永久，写进 `/etc/rc.local` 或 udev 规则）
```bash
# /etc/udev/rules.d/50-usb-power.rules
ACTION=="add", SUBSYSTEM=="usb", TEST=="power/control", ATTR{power/control}="on"
```

### ⭐ 教训
**USB 设备莫名断连，先查 `autosuspend`。**

---

## A.16 ⭐⭐⭐ VMware USB 直通带宽只有约 10-12 MB/s

### 现象
**RealSense D435i 在 VMware 虚拟机里：**

| 分辨率@帧率 | 数据量 | 实测 | 目标 |
|---|---|---|---|
| 640×480@30 | 27.6 MB/s | **8~11 Hz** | 30 |
| 640×480@15 | 13.8 MB/s | **3.5 Hz** | 15 |
| 848×480@10 | 12.2 MB/s | 10.8 Hz | 10 |
| **424×240@30** | **9.2 MB/s** | **30.0 Hz** ✅ | 30 |

### 原因
**VMware USB 直通的等时传输（isochronous）效率远低于原生 USB。
实测带宽上限约 10-12 MB/s（原生 USB 3.0 可达 400 MB/s）。**

**注意：不是 CPU 问题（实测 CPU 空闲 89%），纯粹是 USB 传输瓶颈。**

### 结论
```
如果要在 VM 里用 USB 相机：
    ↓
必须降低分辨率/帧率，让数据量 < 10 MB/s
    ↓
424x240@30（9.2 MB/s）是性能与画质的最佳平衡点
```

**⭐⭐ 真机（直接装 Ubuntu）不受此限 —— 640×480@30 完全没问题。**

### ⭐ 教训
**虚拟化会损失 USB 带宽。做视觉/高帧率项目，真机优于虚拟机。**

---

## A.17 ⭐ `setup.cfg` 的 `$base` 写法（新建 Python 包必踩）

### 现象
```bash
$ ros2 launch mini_camera_real realsense_monitor.launch.py
[ERROR] package 'mini_camera_real' found, but libexec directory
        'install/mini_camera_real/lib/mini_camera_real' does not exist
```

**包编译成功了，但可执行文件找不到。**

### 原因
**`setup.cfg` 写错：**
```ini
# ❌ 错：第二个 $base 应该是包名，不是变量
[develop]
script_dir=$base/lib/$base
[install]
install_scripts=$base/bin
```

**`$base` 是**字面量**（colcon 会替换成 install 目录），后面必须跟**真实包名**。**

### 修复
```ini
# ✅ 对
[develop]
script_dir=$base/lib/mini_camera_real
[install]
install_scripts=$base/lib/mini_camera_real
```

**⭐ 标准 ROS 2 Python 包的 `setup.cfg`：**
```ini
[develop]
script_dir=$base/lib/<package_name>
[install]
install_scripts=$base/lib/<package_name>
```

### ⭐ 教训
**新建 Python 包时，`setup.cfg` 里两处都要写包名。
可以 `cat` 一个 `ros2 pkg create` 生成的包来对照。**

---

---

## A.18 ⭐⭐⭐ 墙钟会突然跳 1.9 秒（VMware Tools + NTP 打架）

### 现象
**做时间戳统计的 30 秒测试里，中间突然有一帧"延迟"算出来 1.98 秒：**

```
t=19s  wall=19.002  mono=19.002   ← 正常
t=22s  wall=21.769  mono=19.824   ← ⚠️ 差了 1.945 秒！
t=25s  wall=25.001  mono=24.994   ← 又恢复正常
```

### 排查

**① 先排除"VM 挂起"：**
```bash
$ python3 -c "import time; print(time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic())"
-0.000      # BOOTTIME == MONOTONIC → 没挂起过
```

**② 再看时间同步服务：**
```bash
$ vmware-toolbox-cmd timesync status
Enabled                                    # ⭐ VMware Tools 在同步

$ systemctl is-active systemd-timesyncd
active                                     # ⭐ NTP 也在同步
```

### 原因
**两个服务都想调 VM 的墙钟：**
```
VMware Tools timesync  ──┐
                          ├──→ 都想"校正"墙钟
systemd-timesyncd (NTP) ──┘
                          ↓
            VM 卡顿时内部时钟落后
                          ↓
            两个服务抢着校正 → 一次拨快 1.945 秒
```

### ⭐⭐ 影响
```
用 time.time() 算间隔
    ↓
时钟跳变时算出 1.98 秒的"假延迟"
    ↓
如果是健康检查（如 brain 的 JB-07-2007）
    ↓
⚠️ 误报警 → blocks_enable: true → 机器人被拒绝使能
    ↓
⭐⭐ 一次 NTP 调整就能让机器人"无缘无故"动不了
```

### ✅ 修复（含验证）

**① 代码层：算间隔一律用 `time.monotonic()`**
```python
# ❌ 用墙钟
start = time.time()
elapsed = time.time() - start    # 时钟跳变时错

# ✅ 用单调时钟
start = time.monotonic()
elapsed = time.monotonic() - start
```

**② 系统层：禁用 VMware Tools 的 timesync（保留 NTP）**

```bash
sudo vmware-toolbox-cmd timesync disable
```

**⭐⭐ 关键：方向不能搞反！**

| 做法 | 结果 |
|---|---|
| ❌ 禁 `systemd-timesyncd`、留 VMware Tools | **还跳 1.919 秒** |
| ✅ 禁 VMware Tools、留 NTP | **0 次跳变** |

**为什么：**
```
VMware Tools timesync = 直接 step（跳变）
systemd-timesyncd/NTP = 平滑 slew（除非偏差过大）
    ↓
⭐⭐ 跳变的元凶是 VMware Tools，不是 NTP
```

### ⭐⭐⭐ 验证数据

**修复前：**
```
45 秒测试：
  跳变次数(>100ms): 1 / 45
  最大 |wall-mono|: 1.9191 秒
  NTP Jitter: 1.465 秒（⚠️ 公网 NTP + 双源打架）
```

**修复后：**
```
45 秒测试：
  跳变次数(>100ms): 0 / 45
  最大 |wall-mono|: 0.0000 秒
  NTP Jitter: 3.710 毫秒      ← ⭐ 降 400 倍
  System clock synchronized: yes
```

**⭐⭐⭐ 一张表看清：**

| 指标 | 修复前 | 修复后 |
|---|---|---|
| 跳变次数（45 秒） | 1 | **0** |
| 最大偏差 | 1.919 秒 | **0.0000 秒** |
| NTP Jitter | 1.465 秒 | **3.7 毫秒** |

### ⭐⭐ 生产环境有没有这个问题？

**分两层看：**

| 问题 | 生产环境（Jetson） | 说明 |
|---|---|---|
| **VMware Tools 跳变** | ❌ **没有** | 纯虚拟化 artifact |
| **NTP 时钟跳变** | ⚠️ **有** | Jetson 无 RTC 电池 → 开机时间错 → NTP 首次同步跳几小时 |
| **需要单调时钟** | ✅ **必须** | 无论哪里 |

**⭐⭐ brain 专门在防这个（`10_brains.sh`）：**

```bash
if timedatectl show -p NTPSynchronized --value 2>/dev/null | grep -qi yes; then
    :   # 正常
else
    warn_l2 JB-01-3006 "系统时间未与 NTP 同步"    # ⭐ 告警
fi
```

**⭐ brain 用的是 **chrony**（不是 systemd-timesyncd），有专门的错误码：**
```
JB-01-3006  系统时间未与 NTP 同步
JB-01-30xx  chrony 状态异常
```

**⭐⭐⭐ 所以：**
```
VMware Tools timesync  = VM 特有（该禁）
NTP / chrony           = 生产必须有（brain 有告警码）
算间隔用单调时间        = ⭐ 无论哪里都该遵守
```

**⭐⭐ 这个坑最好的价值：它**真的**演示了"墙钟会跳"不是理论，
而是在**你的开发环境里就能碰到**的事情。**

---

---

## A.19 ⭐⭐⭐ 给厂商 launch 传 `camera_namespace`，话题变成三层

### 现象
**相机服务启动后，`CameraStatus` 永远 `frame_count: 0`，看门狗报 `color=never`，
systemd 无限重启（实测 88 次）。**

**但手动 `ros2 launch realsense2_camera rs_launch.py ...` 完全正常（30 Hz）。**

### 排查

**① 看节点名：**
```
服务启动:  [camera.camera.camera]   ← ⚠️ 三重
手动启动:  [camera.camera]          ← ✅ 两重
```

**② 看厂商 launch 的默认值：**
```python
# /opt/ros/humble/share/realsense2_camera/launch/rs_launch.py
{'name': 'camera_name',      'default': 'camera'},
{'name': 'camera_namespace', 'default': 'camera'},
```

**③ 关键：节点内部**还会再拼一层 `camera_name`**

### 根因

```
厂商默认：
  camera_namespace = 'camera'
  camera_name      = 'camera'
      ↓
  节点 ns = /camera
  话题前缀 = camera（节点内部再加）
      ↓
  ⭐ 最终话题 = /camera/camera/color/image_raw    ✅ 两重

我传了：
  camera_namespace = '/camera/camera'    ← ⚠️ 带前导斜杠且已含 camera
      ↓
  节点 ns = /camera/camera（多一层）
  话题前缀 = camera
      ↓
  ⭐⭐ 实际话题 = /camera/camera/camera/color/image_raw   ❌ 三重！
```

**⭐⭐ 而看门狗和监控订阅的是 `/camera/camera/color/...`（两重）→ 永远收不到。**

### ✅ 修复

```python
# ❌ 错：自己传 camera_namespace
IncludeLaunchDescription(
    PythonLaunchDescriptionSource(rs_launch),
    launch_arguments={
        'camera_namespace': '/camera/camera',   # ⚠️ 变三层
        ...
    }.items(),
)

# ✅ 对：不传，用厂商默认值（天然就是 /camera/camera）
IncludeLaunchDescription(
    PythonLaunchDescriptionSource(rs_launch),
    launch_arguments={
        'enable_color': 'true',
        'enable_depth': enable_depth,
        # ⭐ 不传 camera_namespace / camera_name
        ...
    }.items(),
)
```

### ⭐ 教训

> **给厂商 launch 传 namespace 前，先 `cat` 它的默认值，
> 并确认节点内部是否还会再加一层前缀。**
>
> **⭐⭐ "看起来更明确"的显式传参，可能把本来对的变成错的。**

**⭐ 排查技巧：`ros2 node list` 看节点名的层数，一眼就能发现。**

---

## A.20 ⭐⭐ 两个相机进程抢同一个 USB 设备（假停滞 + 重启风暴）

### 现象
```
image_raw 频率:   8.9 Hz      ← 正常应该 30 Hz
CameraInfo 频率:  1.5 Hz      ← 更惨
看门狗: 判定"停滞" → status=20 → 无限重启
```

### 根因

**手动测试用的 `setsid ros2 launch ...` 留下孤儿进程，没被清理：**
```
ps -eo pid,args | grep realsense2_camera_node
  3408  realsense2_camera_node    ← ⭐ 孤儿（手动测试残留）
  6185  realsense2_camera_node    ← 服务启动的
      ↓
  两个进程抢同一个 /dev/video0
      ↓
  ⭐⭐ USB 是独占设备，两边都只能拿到残缺数据
      ↓
  实测：30 Hz 掉到 1.5 Hz
```

**⭐⭐ 更坑的是：看门狗看到 1.5 Hz < 5 秒阈值，判定"停滞"，
于是重启 → 重启后还是两个进程抢 → 又停滞 → 无限重启。**

### ✅ 修复：单实例保护（两道防线）

**① `flock` 文件锁 —— 防两个【脚本】同时启动**

```bash
LOCKFILE="/tmp/mini-realsense.lock"
exec 200>"$LOCKFILE"
if ! flock -n 200; then
    echo "[camera-supervisor] ⚠️ 已有 start_realsense.sh 实例在运行，本次放弃" >&2
    exit 0
fi
```

**② `pgrep` 检查 —— 防【孤儿相机进程】（锁管不到的）**

```bash
if pgrep -f '[r]ealsense2_camera_node' >/dev/null 2>&1; then
    echo "[camera-supervisor] ⚠️ 检测到已有 realsense2_camera_node 进程，放弃启动：" >&2
    pgrep -af '[r]ealsense2_camera_node' | head -3 | sed 's/^/    /' >&2
    echo "[camera-supervisor]    请先清理: pkill -9 -f '[r]ealsense2_camera_node'" >&2
    exit 0
fi
```

**⭐⭐ 为什么用 `exit 0` 而不是 `exit 1`：**
```
exit 1 → systemd 认为"失败" → Restart=on-failure → 重启
      → 又冲突 → 又失败 → ⭐ 重启风暴

exit 0 → systemd 认为"正常退出" → 不重启
      → 服务状态 inactive（干净停下）
```

### ⭐ 教训

> **① USB / 摄像头 / 串口等**独占设备**，必须做单实例保护。**
> **② 重启风暴往往是**症状**，根因在别处（这里是设备冲突 + namespace 错）。**
> **③ 加 `StartLimitIntervalSec` + `StartLimitBurst` 兜底，别让风暴烧 CPU。**

**⭐⭐ 排查技巧：先手动启动一次，如果**手动正常但服务不正常**，
说明问题在服务的启动方式（参数/环境/冲突），不在硬件。**

---
