# 附录 A 踩坑记录

> 本附录收录实际环境中复现过的 20 条问题记录，按"现象、排查、根因、修复、教训"五段组织。现象给出可观测的输出与实测数据；排查给出定位手段；根因给出确定的原因；修复给出可执行的措施；教训给出可迁移的判断。文中数据均取自实测，未作修饰，随实践持续增补。

---

## A.1 heredoc 的结束标记被写入文件

### 现象

```text
File "camera_publisher.py", line 28, in <module>
    PYEOF
NameError: name 'PYEOF' is not defined
```

### 排查

`PYEOF` 出现在解释器的错误定位行上，说明它已被当作 Python 源码执行。据此逐项核对 *heredoc* 结束标记的合法条件：

1. 标记须单独占一行；
2. 该行行首不得有空格或制表符；
3. 该行之后须仍有换行。

三条中任一条不满足，标记即被 shell 当作正文写入文件。最常见的成因是粘贴最后一行时未带回车。

### 根因

**`<< 'PYEOF'` 的终止条件是对"整行严格等于 `PYEOF`"的匹配，而非对标记串的包含匹配。** 末行缺少换行符、或标记前置空格时，匹配失败，标记本身成为被写入的内容，于是 Python 解释到该行时按未定义变量求值并报 `NameError`。

### 修复

```bash
sed -i '/^PYEOF$/d' <文件>
python3 -m py_compile <文件> && echo "语法正确"
```

### 教训

**凡出现 `NameError: name 'XXX' is not defined`，且 `XXX` 形如标记符（`PYEOF`、`EOF`、`END`），应首先怀疑 *heredoc* 或引号未闭合。**

> 注：`sed -i '/^PYEOF$/d'` 仅删除与标记完全相同的行，不会波及其余代码；删除后须以 `python3 -m py_compile` 复核语法，不能仅凭文件内容目视判断。

---

## A.2 误判 `ros2 pkg create` 生成了 `build/`、`install/`、`log/`

### 现象

仅执行 `ros2 pkg create`，却观察到工作区中出现 `build/`、`install/`、`log/` 三个目录，据此认为该命令负责生成编译产物。

### 排查

以目录修改时间判定创建者，而非依赖记忆：

```bash
stat -c '%y %n' ~/mini_robot/30_ros_ws/src ~/mini_robot/30_ros_ws/build ~/mini_robot/30_ros_ws/install
```

```text
17:15:32 src     ← pkg create
17:14:18 build   ← 更早的空编译
```

`build` 的时间戳早于 `src`，故 `build/` 不可能由本次 `pkg create` 产生。

### 根因

两个命令的职责边界互不重叠，见表 A-1。

**表 A-1　`ros2 pkg create` 与 `colcon build` 的职责边界**

| 命令 | 影响范围 |
|---|---|
| `ros2 pkg create` | **仅创建 `src/<包名>/`** |
| `colcon build` | **仅创建或更新 `build/`、`install/`、`log/`** |

### 修复

本记录不涉及系统改动，修正对象为判断方法：判断"谁产生了什么"，应以时间戳、日志与缓存三者的交叉验证为准。三条证据见表 A-2。

**表 A-2　关于编译是否执行的三条交叉验证**

| 检查 | 观测结果 | 推论 |
|---|---|---|
| `ls ~/mini_robot/30_ros_ws` | 仅存在 `src` | 编译未执行（0 个包也会创建目录） |
| `~/.colcon` 目录是否存在 | 不存在，无缓存 | 从未成功构建 |
| `command -v colcon` | 有输出 | 不是"命令找不到" |

**三项证据一致，唯一结论为：编译命令未执行。**

### 教训

**时间戳优先于记忆，日志优先于推测。** 任何"某个命令生成了某个产物"的判断，都应先取时间戳与日志，再下结论。

---

## A.3 `colcon` 无需 source，`ros2` 需要 source

### 现象

同一终端内，`colcon` 可直接调用，而 `ros2` 必须先加载 ROS 环境脚本才可执行。

### 排查

分别确认两条命令的解析路径：`command -v colcon` 指向 `/usr/bin/` 下的系统命令，位于默认 `PATH` 之内；`ros2` 不在默认 `PATH` 中，其可用性由环境脚本注入。

### 根因

差异源于安装位置与安装方式，见表 A-3。

**表 A-3　两条命令的安装位置与 source 依赖**

| 命令 | 安装位置 | 安装方式 | 是否需要 source |
|---|---|---|---|
| `ros2` | `/opt/ros/humble/bin/` | ROS 发行版 | 必须 |
| **`colcon`** | **`/usr/bin/`** | **apt 独立安装** | **不需要** |

### 修复

在每个新 shell 中先加载 ROS 环境，再调用 `ros2`：

```bash
source /opt/ros/humble/setup.bash
```

### 教训

**`colcon` 可用并不表示 ROS 环境已就绪。** 判断环境是否加载，应检查 `ros2` 能否执行或 `$ROS_DISTRO` 是否有值，不能以 `colcon` 是否可用代替。

---

## A.4 VS Code Remote-SSH 首次连接停留在下载阶段

### 现象

`~/.vscode-server` 仅有数 MB，服务端日志停留于 `Downloading Visual Studio Code server`，长时间无进展。

### 排查

比对虚拟机与宿主机两端对同一服务端包（184.9 MB）的下载速度，见表 A-4。

**表 A-4　服务端包（184.9 MB）下载速度实测**

| 下载位置 | 实测速度 | 预计耗时 |
|---|---|---|
| **虚拟机（经 NAT）** | **0.05 MB/s** | **约 48 分钟** |
| **Windows 直连** | **1.99 MB/s** | **约 1.5 分钟** |

**两端相差约 40 倍，瓶颈位于虚拟机的 NAT 出口，而非远端服务器。**

### 根因

*Remote-SSH* 默认由远端主机发起下载，而虚拟机的 NAT 网络出口带宽远低于宿主机直连，故同一资源在两端的耗时相差一个数量级以上。

### 修复

将下载动作改由本地（Windows）执行，在 VS Code 的 `settings.json` 中设置：

```json
// VS Code settings.json
"remote.SSH.localServerDownload": "always"
```

设置后执行 `Remote-SSH: Kill VS Code Server on Host` 清除未完成的残留，再重新连接。

### 教训

**"首次连接卡在下载"一类现象，应先用下载速率定位瓶颈位于网络出口还是远端服务，再决定由哪一端发起下载。**

> 注：服务端包的 URL 中，commit 标识以冒号连接，不是斜杠：

```text
https://update.code.visualstudio.com/commit:<hash>/server-linux-x64/stable
                              ↑ 冒号
```

> 注意：仅修改 `settings.json` 而不清理宿主上的半成品目录时，重连仍可能停在旧的下载状态。

---

## A.5 空工作区编译同样返回成功

### 现象

```text
Summary: 0 packages finished [0.21s]
```

命令退出码为 0，但未编译任何包。

### 排查

检查构建摘要中的包计数：`0 packages finished` 表明参与构建的包数为 0，而退出码仍为 0，二者不一致即说明退出码不能作为编译是否发生的判据。

### 根因

**`colcon build` 的退出码反映的是"命令是否出错"，而非"是否有包被编译"。** 工作区内无包时命令正常结束，返回 0，同时仍按固定流程创建 `build/`、`install/`、`log/` 三个目录。

### 修复

以 `install/<包名>/` 是否存在作为编译是否生效的判据：

```bash
ls ~/mini_robot/30_ros_ws/install/<包名>
```

### 教训

**退出码 0 只说明命令未出错，不说明产物已生成。** 验证编译结果必须检查 `install/<包名>/`，这与 A.2 中"以时间戳与日志判定产生者"属同一类方法。

---

## A.6 修改 Python 代码后未重新 build

### 现象

修改 `src/` 下的 Python 源文件后，以 `ros2 run` 启动的节点仍执行修改前的逻辑。

### 排查

比对执行对象与编辑对象：`ros2 run` 执行的是 `install/` 中的副本，而编辑的是 `src/` 中的源文件，两者之间不存在自动同步。

### 根因

`colcon build` 以复制方式将源文件安装到 `install/`，源文件与安装副本相互独立：

```text
src/ 源文件（被编辑）
  → colcon build 复制
  → install/ 副本（被 ros2 run 执行）
  → 未重新 build 时两者不一致
```

### 修复

修改代码后重新构建，或改用 *symlink-install* 安装：

```bash
colcon build --packages-select mini_camera
# 或（推荐）：修改代码免重新编译
colcon build --packages-select mini_camera --symlink-install
```

### 教训

**采用 *symlink-install* 后，`install/` 中的条目成为指向 `src/` 的符号链接，此后修改 Python 代码无需重新 build。**

> 注意：*symlink-install* 仅免除 Python 等解释型代码的重新安装；C++ 源码变更仍须重新编译。

---

## 诊断工具箱

以下命令用于快速判定问题归属，各条记录中的排查步骤多由此派生。

### ① 判断"谁产生了什么"

```bash
stat -c '%y %n' <目标>
```

### ② 判断编译是否实际执行

```bash
ls ~/.colcon                                       # 有缓存 = 编译过
cat ~/mini_robot/30_ros_ws/log/latest_build/events.log | tail -20
ls ~/mini_robot/30_ros_ws/install/<包名> 2>/dev/null
```

### ③ 判断节点是否存活

```bash
ros2 node list
ros2 node info /<节点>
ps aux | grep <进程名>
```

### ④ 判断话题是否有数据

```bash
ros2 topic list
ros2 topic info <话题>     # 输出 Publisher / Subscription count
ros2 topic hz <话题>
ros2 topic echo <话题> --once
```

### ⑤ 判断 Python 语法是否正确（不执行）

```bash
python3 -m py_compile <文件>
```

### ⑥ 清理环境

```bash
pkill -f camera_publisher
cd ~/mini_robot/30_ros_ws && rm -rf build install log
```

---

## A.7 `set -u` 打断 `source setup.bash`

### 现象

```bash
$ ./build_ws.sh
/opt/ros/humble/setup.bash: line 8: AMENT_TRACE_SETUP_FILES: unbound variable
```

### 排查

报错位置在 `setup.bash` 的 `line 8`，而非脚本自身，说明异常由被 *source* 的文件触发；再核对脚本首部的 shell 选项，可知 `set -euo pipefail` 中的 `-u` 处于生效状态。

### 根因

**脚本中 `set -euo pipefail` 的 `-u` 选项使"引用未定义变量"立即成为致命错误，而 ROS 的 `setup.bash` 内部引用了通常未定义的 `AMENT_TRACE_SETUP_FILES`。** 两种约定叠加，导致 *source* 在中间失败。

### 修复

在 *source* 前后成对关闭与恢复 `-u`：

```bash
set +u   # 先关闭 -u
source /opt/ros/humble/setup.bash
set -u   # 再恢复
```

### 教训

**任何在 `set -euo pipefail` 脚本中 *source* ROS 环境的位置，都必须以 `set +u` / `set -u` 成对包裹。** brain 的 `50_scripts/build_ws.sh` 即包含这对设置。

---

## A.8 rclpy 在 Ctrl+C 时抛出 `ExternalShutdownException`

### 现象

节点仅捕获 `KeyboardInterrupt`：

```python
try:
    rclpy.spin(node)
except KeyboardInterrupt:   # 只捕获此异常
    pass
```

Ctrl+C 退出时日志输出 Traceback：

```text
Traceback (most recent call last):
  File ".../camera_publisher.py", line 68, in main
    rclpy.spin(node)
rclpy.executors.ExternalShutdownException
```

### 排查

Traceback 的异常类型为 `rclpy.executors.ExternalShutdownException`，不是 `KeyboardInterrupt`，说明中断信号已被 *rclpy* 内部接管并转换为自有异常，`except KeyboardInterrupt` 自然无法命中。

### 根因

**rclpy 自行接管了 SIGINT：终端的 Ctrl+C 或 `kill -INT` 到达后，rclpy 抛出 `ExternalShutdownException`，不再向上传递 Python 默认的 `KeyboardInterrupt`。**

### 修复

两个异常同时捕获，并在 `finally` 中释放资源：

```python
from rclpy.executors import ExternalShutdownException

try:
    rclpy.spin(node)
except (KeyboardInterrupt, ExternalShutdownException):   # 两个都捕获
    pass
finally:
    node.destroy_node()
    if rclpy.ok():
        rclpy.shutdown()
```

> 注：brain 工程中 `ExternalShutdownException` 共出现 **75 处**，分布于 8 个以上文件，标准写法即 `except (KeyboardInterrupt, ExternalShutdownException):`。该写法可视为本工程的事实标准。

### 教训

**不处理该异常时，每次退出都会打印 Traceback、退出码非 0，systemd 记为失败；处理后为干净退出，systemd 判定为"正常停止"。** 退出路径的整洁与否直接影响服务管理器的判定，不能视为单纯的日志噪音。

---

## A.9 `echo >>` 拼接末行，`sed -i` 误删整行

### 现象

对照实验中实测，两步操作连锁导致语法错误：

```bash
# ① 文件末尾没有换行符
$ echo '# 测试注释' >> camera_publisher.py

# ② 结果：注释拼接到了 main() 同一行
if __name__ == '__main__':
    main()# 测试注释 ← 与上一行粘连

# ③ 清理时
$ sed -i '/测试注释/d' camera_publisher.py
# 删除整行 → 把 main() 一并删除

# ④ 结果语法被破坏
IndentationError: expected an indented block after 'if' statement
```

### 排查

由结果反推两处副作用：注释粘在 `main()` 行末，说明写入位置是文件最后一个字节之后，而非新起一行；`main()` 随注释一同消失，说明删除单位是整行，而非匹配片段。

### 根因

两类文本操作的作用范围与直觉不符，见表 A-5。

**表 A-5　两类文本操作的副作用**

| 操作 | 实际行为 |
|---|---|
| `echo ... >> file` | 文件末尾无换行符时，**拼接到最后一行的末尾** |
| `sed -i '/pattern/d'` | 删除**匹配的整行**，无论该行还包含何种代码 |

### 修复

```bash
# ① 追加前先确保换行
echo "" >> file && echo "# 注释" >> file

# ② 或直接使用 Python（最稳妥）
python3 -c "open('file','a').write('\n# 注释\n')"

# ③ 修改代码使用 nano / vim，不用 sed
nano file
```

### 教训

**`sed -i` 属行级替换，作用范围不以编辑者预期的片段为界；改动代码前先 `cp file file.bak`，改动后以 `python3 -m py_compile` 复核。**

> 注意：`sed -i` 就地改写文件且不生成备份（GNU sed 加 `-i.bak` 时才保留），在无版本控制的目录中应视为不可逆操作。

---

## A.10 `VAR=value source script` 的赋值不生效

### 现象

```bash
$ ROS_DOMAIN_ID=88 source setup_env.sh
$ echo $ROS_DOMAIN_ID
# 输出为空，不是 88
```

### 排查

在 *source* 之后立即回读变量，值为空，说明行内赋值未进入当前 shell 的环境；若脚本自身正常工作，则问题只能出在赋值的作用对象上。

### 根因

**POSIX 规定，`VAR=value command` 形式的临时变量赋值只对"外部命令"生效；`source`、`export`、`cd` 等 shell 内建命令不在此列，其执行环境不会收到该变量。**

### 修复

先 `export` 再 *source*：

```bash
export ROS_DOMAIN_ID=88   # 先 export
source setup_env.sh
# → ROS_DOMAIN_ID=88
```

### 教训

**需要向被 *source* 的脚本传递变量，必须使用 `export`；行内前置赋值对 shell 内建命令无效。**

---

## A.11 定时器回调与 shutdown 的竞态

### 现象

Ctrl+C 关闭节点时偶发 Traceback：

```text
File ".../camera_publisher.py", line 47, in tick
    self.pub.publish(msg)
rclpy._rclpy_pybind11.InvalidHandle
```

### 排查

该异常与 Ctrl+C 的到达时机相关：中断落在定时器回调执行期间必现，落在其余时刻不出现，属典型竞态特征，而非稳定的逻辑错误。

### 根因

**shutdown 启动后，执行队列中已排入的定时器回调仍会被执行一次；此时 `publish()` 所依赖的上下文已失效，因而抛出 `InvalidHandle`。** 触发概率取决于按键时机，容易被忽略。

### 修复

在回调入口处加状态防御：

```python
def tick(self):
    if not rclpy.ok():   # 防御
        return
        ...
```

> 注：brain 工程中 `rclpy.ok()` 共出现 **122 处**，即为此类防御的逐点铺设。

### 教训

**偶发异常优先按竞态处理：凡在回调中访问通信句柄，都应在入口处检查 `rclpy.ok()`。** 与 A.8 的退出路径处理配合，可覆盖"运行中"与"退出中"两个阶段的失效句柄。

---

## A.12 `--clean` 后残留的 "path doesn't exist" 警告

### 现象

```bash
$ ./build_ws.sh --clean
>>> 清理后重建
WARNING: The path '/home/ubuntu/mini_robot/30_ros_ws/install/mini_camera'
         in the environment variable AMENT_PREFIX_PATH doesn't exist
```

### 排查

警告条目指向已被删除的 `install/` 子目录。回读当前 shell 的 `AMENT_PREFIX_PATH`，其中仍保留旧路径；而 `source setup_env.sh` 只在目标文件存在时追加条目，不会移除已有条目，故旧路径无从清除。

### 根因

`rm -rf install/` 只删除磁盘目录，环境变量中记录的路径条目不受影响，于是形成"变量指向不存在路径"的悬空引用。

### 修复

删除目录后，把指向本工作区的路径从相关变量中摘除：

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

关键实现点有三：

1. `${!var}` 为 bash 间接引用，以变量名取值；
2. `paste -sd ':' -` 将多行合并为冒号分隔的单行；
3. `grep -v ... || true` 用于兜底：无匹配行时 `grep` 返回 1，在 `pipefail` 下会使脚本整体退出。

### 教训

**清理构建产物必须同时清理环境变量。** `--clean` 的完整语义是"删除目录 + 摘除路径"，缺一即留下悬空引用。

---

## A.13 VMware 虚拟机的 USB 控制器仅 1.1（D435i 不被识别）

### 现象

**RealSense D435i 接入主机后，Windows 设备管理器中不可见，虚拟机内 `lsusb` 亦不可见。**

### 排查

查看虚拟机内的 USB 控制器与速率：

```bash
$ lsusb -t
Bus 01: uhci_hcd/2p, 12M   ← 仅 USB 1.1
```

同时检查 `.vmx` 配置中的控制器开关，`usb_xhci.present` 为 `"FALSE"`。

### 根因

**虚拟机未启用 *xHCI* 控制器，仅保留 12 Mbps 的 *UHCI* 控制器；而 D435i 需要 USB 3.0（5 Gbps）链路，带宽相差两个数量级以上，设备无法完成枚举。** 设备不被枚举，宿主机侧亦无从直通。

### 修复

关闭虚拟机，修改 `.vmx` 配置：

```ini
usb_xhci.present = "TRUE"
```

重启后复核控制器速率：

```text
$ lsusb -t
Bus 03: xhci_hcd/4p, 10000M   ← USB 3.1
Bus 02: xhci_hcd/4p, 480M     ← USB 2.0
```

### 教训

**VMware 默认不启用 USB 3.0；使用 USB 相机或其他高速设备前，必须先在 `.vmx` 中开启 *xHCI*。** 该步骤只有在虚拟机关机状态下修改才生效。

---

## A.14 `uvcvideo` 模块缺失（UVC 摄像头全部不可用）

### 现象

```bash
$ sudo modprobe uvcvideo
modprobe: FATAL: Module uvcvideo not found in directory /lib/modules/5.15.0-208-generic
```

无 *uvcvideo* 即无 `/dev/video*`，任何 UVC 摄像头均不可用。

### 排查

确认内核模块包的实际安装情况：

```bash
$ dpkg -l | grep linux-modules
ii linux-modules-5.15.0-208-generic   ← 仅基础模块
（无 linux-modules-extra）
```

模块目录中不存在 `uvcvideo.ko`，与 `dpkg` 的包列表互相印证。

### 根因

**Ubuntu 将 UVC 驱动置于 `linux-modules-extra-<内核版本>` 包中，该包默认不随基础系统安装；`linux-modules-<内核版本>` 不含该模块。**

### 修复

```bash
sudo apt install -y linux-modules-extra-$(uname -r)
sudo modprobe uvcvideo
```

验证模块与其依赖已加载：

```bash
$ lsmod | grep uvc
uvcvideo 118784 0
videobuf2_vmalloc 20480 1 uvcvideo
videodev 258048 3 ...
```

### 教训

**`linux-modules-5.15.0-xxx` 与 `linux-modules-extra-5.15.0-xxx` 是两个不同的包；摄像头、WiFi、蓝牙等驱动通常位于 *extra* 包中。** 内核升级后需同步安装新版本的 *extra* 包，否则驱动随升级再次缺失。

---

## A.15 USB autosuspend 导致设备自动断开

### 现象

相机接入后工作数十秒即断开：

```text
[224.7] usb 3-1: new SuperSpeed USB device number 2 using xhci_hcd
[269.3] usb 3-1: USB disconnect, device number 2   ← 45 秒后断开
```

### 排查

读取 *usbcore* 的自动挂起参数：

```bash
$ cat /sys/module/usbcore/parameters/autosuspend
2      # 2 秒无活动即挂起
```

参数为正值且设备处于空闲即挂起状态，与"工作数十秒后断开"的时间特征吻合。

### 根因

**Linux USB 的电源管理默认在设备空闲后自动挂起，*autosuspend* 取值为 2 秒；设备在挂起与唤醒的转换中失去响应，表现为主动断开。**

### 修复

1. **临时**：全局关闭自动挂起。

```bash
sudo sh -c 'echo -1 > /sys/module/usbcore/parameters/autosuspend'
```

2. **永久**：写入 udev 规则（或 `/etc/rc.local`）。

```bash
# /etc/udev/rules.d/50-usb-power.rules
ACTION=="add", SUBSYSTEM=="usb", TEST=="power/control", ATTR{power/control}="on"
```

### 教训

**USB 设备出现无规律断连时，应首先检查 *autosuspend* 取值，再排查线缆与供电。**

> 注意：`/sys/module/usbcore/parameters/autosuspend` 是全局参数，会同时作用于该主机上的所有 USB 设备；生产环境应以 udev 规则按设备设定 `power/control`，不宜整体关闭。

---

## A.16 VMware USB 直通带宽仅约 10–12 MB/s

### 现象

RealSense D435i 在 VMware 虚拟机内的实测帧率见表 A-6，多数配置达不到目标帧率。

**表 A-6　D435i 在虚拟机内的帧率实测**

| 分辨率@帧率 | 数据量 | 实测帧率 | 目标帧率 |
|---|---|---|---|
| 640×480@30 | 27.6 MB/s | **8~11 Hz** | 30 |
| 640×480@15 | 13.8 MB/s | **3.5 Hz** | 15 |
| 848×480@10 | 12.2 MB/s | 10.8 Hz | 10 |
| **424×240@30** | **9.2 MB/s** | **30.0 Hz** | 30 |

### 排查

**同时实测 CPU 空闲率 89%，可排除算力瓶颈；问题定位在 USB 传输链路而非主机负载。**

### 根因

**VMware 的 USB 直通对等时传输（*isochronous*）的转换效率远低于原生 USB，实测带宽上限约 10–12 MB/s，而原生 USB 3.0 可达 400 MB/s。** 数据量一旦超过该上限，掉帧即按比例出现。

### 修复

在虚拟机内使用 USB 相机时，必须降低分辨率与帧率，使数据量低于 10 MB/s。实测 424×240@30（9.2 MB/s）为性能与画质的最佳平衡点。

> 注：真机（直接安装 Ubuntu）不受此限，640×480@30 可正常运行，无需降规格。

### 教训

**虚拟化会损失 USB 带宽。视觉与高帧率项目应优先使用真机而非虚拟机。**

---

## A.17 `setup.cfg` 中 `$base` 的写法错误

### 现象

```bash
$ ros2 launch mini_camera_real realsense_monitor.launch.py
[ERROR] package 'mini_camera_real' found, but libexec directory
        'install/mini_camera_real/lib/mini_camera_real' does not exist
```

包已编译成功，但可执行文件不可达。

### 排查

对照报错中的期望路径 `install/<包名>/lib/<包名>` 与 `setup.cfg` 的实际内容：错误写法中第二处位置仍为 `$base`，未展开为包名，故脚本被安装到与期望不符的目录。

### 根因

**`$base` 是 *colcon* 的占位变量，会被替换为 `install/` 目录，其后必须紧跟真实包名。** 写法错误时第二处 `$base` 不被替换：

```ini
# 错误：第二处 $base 应为包名，不是变量
[develop]
script_dir=$base/lib/$base
[install]
install_scripts=$base/bin
```

### 修复

两处均写真实包名：

```ini
# 正确
[develop]
script_dir=$base/lib/mini_camera_real
[install]
install_scripts=$base/lib/mini_camera_real
```

标准 ROS 2 Python 包的 `setup.cfg` 模板为：

```ini
[develop]
script_dir=$base/lib/<package_name>
[install]
install_scripts=$base/lib/<package_name>
```

### 教训

**新建 Python 包时，`setup.cfg` 的两处条目均须写包名。** 可用 `cat` 查看 `ros2 pkg create` 生成的模板逐项对照，比重读文档更可靠。

---

## A.18 墙钟突跳约 1.9 秒（VMware Tools 与 NTP 冲突）

### 现象

30 秒时间戳统计中，中间出现一帧"延迟"算出 1.98 秒：

```text
t=19s  wall=19.002  mono=19.002   ← 正常
t=22s  wall=21.769  mono=19.824   ← 相差 1.945 秒
t=25s  wall=25.001  mono=24.994   ← 恢复正常
```

墙钟（`wall`）前跳而单调时钟（`mono`）连续，说明问题出在墙钟本身，而非程序阻塞。

### 排查

**① 先排除虚拟机挂起：**

```bash
$ python3 -c "import time; print(time.clock_gettime(time.CLOCK_BOOTTIME) - time.monotonic())"
-0.000   # BOOTTIME == MONOTONIC，未发生挂起
```

**② 再检查时间同步服务：**

```bash
$ vmware-toolbox-cmd timesync status
Enabled   # VMware Tools 在同步

$ systemctl is-active systemd-timesyncd
active    # NTP 也在同步
```

两个服务同时处于启用状态，构成冲突。

### 根因

**两个校时服务同时试图校正虚拟机墙钟：*VMware Tools timesync* 与 *systemd-timesyncd*（NTP）。** 虚拟机卡顿时内部时钟落后，两者争相校正，其中一方以直接 *step* 的方式拨快墙钟，单次达 1.945 秒。

```text
VMware Tools timesync ──┐
                        ├──→ 均试图校正墙钟
systemd-timesyncd (NTP) ─┘
```

该跳变对依赖墙钟计算的逻辑构成直接影响：

```text
用 time.time() 计算间隔
  → 时钟跳变时算出 1.98 秒的"假延迟"
  → 健康检查（如 brain 的 JB-07-2007）超阈值
  → 误报警 → blocks_enable: true → 机器人被拒绝使能
  → 一次 NTP 调整即可使机器人"无故"无法动作
```

### 修复

**① 代码层：间隔计算一律使用 `time.monotonic()`。**

```python
# 墙钟：时钟跳变时结果错误
start = time.time()
elapsed = time.time() - start

# 单调时钟
start = time.monotonic()
elapsed = time.monotonic() - start
```

**② 系统层：禁用 *VMware Tools* 的 *timesync*，保留 NTP。**

```bash
sudo vmware-toolbox-cmd timesync disable
```

**方向不可反选**，两种组合的实测结果见表 A-7。

**表 A-7　禁用对象的选择与实测结果**

| 做法 | 结果 |
|---|---|
| 禁用 `systemd-timesyncd`，保留 VMware Tools | **仍跳变 1.919 秒** |
| 禁用 VMware Tools，保留 NTP | **0 次跳变** |

原因在于两者的介入方式不同：

```text
VMware Tools timesync   = 直接 step（跳变）
systemd-timesyncd / NTP = 平滑 slew（除非偏差过大）
```

**跳变的来源是 *VMware Tools* 的直接 *step*，而非 NTP 的平滑调整。**

**③ 验证：修复前后各执行 45 秒测试，结果见表 A-8。**

**表 A-8　修复前后 45 秒测试对比**

| 指标 | 修复前 | 修复后 |
|---|---|---|
| 跳变次数（大于 100 ms，45 秒内） | 1 | **0** |
| wall 与 mono 的最大偏差 | 1.9191 秒 | **0.0000 秒** |
| NTP Jitter | 1.465 秒 | **3.710 毫秒** |
| System clock synchronized | — | yes |

> 注：修复前 NTP Jitter 高达 1.465 秒，源于公网 NTP 与 VM 内两个校时源同时干预；修复后降至 3.710 毫秒，降幅约 400 倍。

### 教训

该问题在生产环境中的适用性需分两层判断，见表 A-9。

**表 A-9　该问题在生产环境（Jetson）中的情况**

| 问题 | 生产环境（Jetson） | 说明 |
|---|---|---|
| VMware Tools 引发的跳变 | **没有** | 纯虚拟化产物 |
| NTP 时钟跳变 | **有** | Jetson 无 RTC 电池，开机时间错误，NTP 首次同步会跳数小时 |
| 需要单调时钟 | **必须** | 与是否虚拟化无关 |

brain 对此设有专门防护（`10_brains.sh`）：

```bash
if timedatectl show -p NTPSynchronized --value 2>/dev/null | grep -qi yes; then
    :   # 正常
else
    warn_l2 JB-01-3006 "系统时间未与 NTP 同步"   # 告警
fi
```

brain 使用 *chrony* 而非 *systemd-timesyncd*，对应错误码为：

```text
JB-01-3006  系统时间未与 NTP 同步
JB-01-30xx  chrony 状态异常
```

由此得到三条结论：

1. **VMware Tools 的 *timesync* 属虚拟机专有机制，应当禁用；**
2. **NTP / *chrony* 在生产环境必须保留，brain 以其同步状态设置告警码；**
3. **间隔计算必须使用单调时钟，与运行环境是否虚拟化无关。**

**这条记录的价值在于：墙钟会跳变并非理论假设，在开发环境中即可复现。**

---

## A.19 向厂商 launch 传入 `camera_namespace` 导致话题变为三层

### 现象

**相机服务启动后，`CameraStatus` 恒为 `frame_count: 0`，看门狗报 `color=never`，systemd 无限重启（实测 88 次）。** 而手动执行 `ros2 launch realsense2_camera rs_launch.py ...` 完全正常（30 Hz）。

### 排查

**① 查看节点名层级：**

```text
服务启动: [camera.camera.camera]   ← 三重
手动启动: [camera.camera]          ← 两重
```

**② 查看厂商 *launch* 的默认参数：**

```python
# /opt/ros/humble/share/realsense2_camera/launch/rs_launch.py
{'name': 'camera_name',      'default': 'camera'},
{'name': 'camera_namespace', 'default': 'camera'},
```

**③ 关键点：节点内部还会再拼接一层 `camera_name`。**

### 根因

厂商默认值与显式传值的展开路径不同：

```text
厂商默认：
  camera_namespace = 'camera'
  camera_name      = 'camera'
  → 节点命名空间 = /camera
  → 话题前缀 = camera（节点内部追加）
  → 最终话题 = /camera/camera/color/image_raw（两重）

显式传入：
  camera_namespace = '/camera/camera'   ← 带前导斜杠且已含 camera
  → 节点命名空间 = /camera/camera（多一层）
  → 话题前缀 = camera
  → 实际话题 = /camera/camera/camera/color/image_raw（三重）
```

**看门狗与监控订阅的是两重的 `/camera/camera/color/...`，因而永远收不到数据。** 手动启动正常、服务启动异常，差异正在于是否额外传入了 *namespace*。

### 修复

不传入 `camera_namespace` 与 `camera_name`，使用厂商默认值（其组合天然即 `/camera/camera`）：

```text
# 错误：自行传入 camera_namespace
IncludeLaunchDescription(
    PythonLaunchDescriptionSource(rs_launch),
    launch_arguments={
        'camera_namespace': '/camera/camera',   # 变三层
        ...
    }.items(),
)

# 正确：不传，使用厂商默认值
IncludeLaunchDescription(
    PythonLaunchDescriptionSource(rs_launch),
    launch_arguments={
        'enable_color': 'true',
        'enable_depth': enable_depth,
        # 不传 camera_namespace / camera_name
        ...
    }.items(),
)
```

### 教训

**"看起来更明确"的显式传参，可能把本来正确的配置改错。** 显式并不等于正确，须以实际展开结果为准。

> 注意：给厂商 *launch* 传 *namespace* 之前，须先 `cat` 其默认值，并确认节点内部是否还会再追加一层前缀。

排查技巧：以 `ros2 node list` 观察节点名的层级数，一层之差即可直接暴露问题。

---

## A.20 两个相机进程争用同一 USB 设备（假停滞与重启风暴）

### 现象

```text
image_raw 频率: 8.9 Hz     ← 正常应为 30 Hz
CameraInfo 频率: 1.5 Hz    ← 更低
看门狗: 判定"停滞" → status=20 → 无限重启
```

### 排查

列出手动测试与服务的相机进程：

```bash
ps -eo pid,args | grep realsense2_camera_node
```

```text
 3408 realsense2_camera_node   ← 孤儿进程（手动测试残留）
 6185 realsense2_camera_node   ← 服务启动
```

两个进程同时持有 `/dev/video0`。孤儿进程由手动测试时的 `setsid ros2 launch ...` 遗留，未随终端退出而被回收。

### 根因

**USB 视频设备为独占设备，两个进程争用同一 `/dev/video0` 时，双方只能获得残缺数据流，实测帧率由 30 Hz 降至 1.5 Hz。** 由此形成正反馈：

```text
看门狗观测到 1.5 Hz < 5 秒阈值
  → 判定"停滞"
  → 重启服务
  → 重启后仍为两进程争用
  → 再次停滞
  → 无限重启
```

### 修复：单实例保护（两道防线）

**① `flock` 文件锁，防止两个脚本实例同时启动。**

```bash
LOCKFILE="/tmp/mini-realsense.lock"
exec 200>"$LOCKFILE"
if ! flock -n 200; then
    echo "[camera-supervisor] 已有 start_realsense.sh 实例在运行，本次放弃" >&2
    exit 0
fi
```

**② `pgrep` 检查，防止孤儿相机进程（文件锁无法覆盖）。**

```bash
if pgrep -f '[r]ealsense2_camera_node' >/dev/null 2>&1; then
    echo "[camera-supervisor] 检测到已有 realsense2_camera_node 进程，放弃启动：" >&2
    pgrep -af '[r]ealsense2_camera_node' | head -3 | sed 's/^/ /' >&2
    echo "[camera-supervisor] 请先清理: pkill -9 -f '[r]ealsense2_camera_node'" >&2
    exit 0
fi
```

退出码取 `exit 0` 而非 `exit 1`，原因在于 systemd 的判定语义：

```text
exit 1 → systemd 判定"失败" → Restart=on-failure → 重启
         → 再次冲突 → 再次失败 → 重启风暴

exit 0 → systemd 判定"正常退出" → 不重启
         → 服务状态 inactive（干净停止）
```

### 教训

1. **USB、摄像头、串口等独占设备必须做单实例保护；**
2. **重启风暴通常是症状，根因在别处（本例为设备争用与 *namespace* 错误）；**
3. **应设置 `StartLimitIntervalSec` 与 `StartLimitBurst` 兜底，避免重启风暴耗尽 CPU。**

> 注意：`exit 0` 仅适用于"已有实例、主动放弃启动"这一路径；真正的启动失败（如设备不存在）仍应返回非 0，否则故障被静默吞掉。

排查顺序：先手动启动一次。若手动正常而服务异常，则问题位于服务的启动方式（参数、环境、进程冲突），而非硬件本身。
