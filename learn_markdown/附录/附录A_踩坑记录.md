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
