#!/usr/bin/env bash
# ============================================
# start_realsense.sh —— 启动 RealSense D435i（监督者模式）
#
# ⭐ 位置变更：从 50_scripts/ 移到 50_scripts/bringup/（学 brain 的目录结构）
#
# ⭐ 设计来源：brain 的 50_scripts/bringup/start_camera.sh
#
# 职责：
#   ① 启动 mini_camera_real 的 launch（相机驱动 + 监控节点一起）
#   ② 启动看门狗（camera_watchdog.py）监视数据流
#   ③ wait -n：任意一个退出 → 脚本退出 → systemd 重启整个栈
#
# 为什么用 mini_camera_real 的 launch 而不是 realsense2_camera 的：
#   realsense2_camera 的 rs_launch.py 只启动相机驱动，
#   不会启动我们的 real_camera_monitor（发 CameraStatus 的节点）。
#   mini_camera_real 的 launch 把两者编排在一起。
#
# 用法：
#   ./start_realsense.sh                          # 正常启动（含看门狗）
#   MINI_CAMERA_WATCHDOG=0 ./start_realsense.sh   # 调试时不带看门狗
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

set +u
# ⭐ 注意路径：本脚本在 50_scripts/bringup/，setup_env.sh 在 40_config/
source "$HERE/../../40_config/setup_env.sh"
set -u

CFG="$MINI_WS/40_config/realsense.yaml"
if [ ! -f "$CFG" ]; then
    echo "❌ 找不到 $CFG" >&2
    exit 1
fi

# ⭐ 从 YAML 读参数（用环境变量传给 python，避免引号问题）
read_cfg() {
    CFG_PATH="$CFG" KEY="$1" python3 -c '
import os, yaml
d = yaml.safe_load(open(os.environ["CFG_PATH"]))
v = d.get(os.environ["KEY"])
print("" if v is None else v)
'
}

DOMAIN_ID="$(read_cfg ros_domain_id)"
COLOR_PROFILE="$(read_cfg color_profile)"
DEPTH_PROFILE="$(read_cfg depth_profile)"
DEPTH_PROFILE="${DEPTH_PROFILE:-424x240x15}"
ENABLE_DEPTH="$(read_cfg enable_depth)"
ENABLE_IMU="$(read_cfg enable_imu)"
ENABLE_INFRA="$(read_cfg enable_infra)"
ENABLE_SYNC="$(read_cfg enable_sync)"
CAMERA_NS="$(read_cfg camera_namespace)"

# ⭐ YAML 的 Python bool 读出来是 "False"/"True"，ROS launch 要小写
ENABLE_DEPTH="$(echo "$ENABLE_DEPTH" | tr '[:upper:]' '[:lower:]')"
ENABLE_IMU="$(echo "$ENABLE_IMU" | tr '[:upper:]' '[:lower:]')"
ENABLE_INFRA="$(echo "$ENABLE_INFRA" | tr '[:upper:]' '[:lower:]')"
ENABLE_SYNC="$(echo "$ENABLE_SYNC" | tr '[:upper:]' '[:lower:]')"
# 空值回落为 false，避免 YAML 缺键时传给 launch 空字符串
ENABLE_IMU="${ENABLE_IMU:-false}"
ENABLE_INFRA="${ENABLE_INFRA:-false}"
ENABLE_SYNC="${ENABLE_SYNC:-false}"

# ⭐ 从 color_profile（如 424x240x30）解析出帧率 → 传给监控节点
TARGET_FPS="$(echo "$COLOR_PROFILE" | awk -F'x' '{print $3}')"
[ -n "$TARGET_FPS" ] || TARGET_FPS=30

# ⭐ 域必须在 rclpy 初始化前设置
export ROS_DOMAIN_ID="${DOMAIN_ID:-42}"
export MINI_CAMERA_NAMESPACE="${CAMERA_NS:-/camera/camera}"
# ⭐ 看门狗监视哪些流（彩色必看；深度开了才看）
if [ "${ENABLE_DEPTH}" = "true" ]; then
    export MINI_CAMERA_WATCH_STREAMS="color,depth"
else
    export MINI_CAMERA_WATCH_STREAMS="color"
fi

echo ">>> RealSense 配置:"
echo "    域:        $ROS_DOMAIN_ID"
echo "    命名空间:  $MINI_CAMERA_NAMESPACE"
echo "    彩色:      $COLOR_PROFILE（目标 ${TARGET_FPS} fps）"
echo "    深度格式:  $DEPTH_PROFILE"
echo "    深度:      $ENABLE_DEPTH"
echo "    IMU:       $ENABLE_IMU"
echo "    左右红外:  $ENABLE_INFRA"
echo "    多流对齐:  $ENABLE_SYNC"
echo "    看门狗:    $MINI_CAMERA_WATCH_STREAMS"

WATCHDOG="$HERE/camera_watchdog.py"
CAMERA_PID=""
WATCHDOG_PID=""

# ⭐ 优雅关闭（三级升级，抄 brain 的做法）
shutdown_all() {
    trap - INT TERM EXIT
    if [ -n "$CAMERA_PID" ] && kill -0 "$CAMERA_PID" 2>/dev/null; then
        kill -INT "$CAMERA_PID" 2>/dev/null || true
        for _ in {1..50}; do
            kill -0 "$CAMERA_PID" 2>/dev/null || break
            sleep 0.1
        done
    fi
    if [ -n "$CAMERA_PID" ] && kill -0 "$CAMERA_PID" 2>/dev/null; then
        echo "[camera-supervisor] launch 忽略 SIGINT，改发 SIGTERM" >&2
        kill -TERM "$CAMERA_PID" 2>/dev/null || true
        for _ in {1..20}; do
            kill -0 "$CAMERA_PID" 2>/dev/null || break
            sleep 0.1
        done
    fi
    if [ -n "$CAMERA_PID" ] && kill -0 "$CAMERA_PID" 2>/dev/null; then
        echo "[camera-supervisor] launch 忽略 SIGTERM，改发 SIGKILL（整个进程组）" >&2
        # ⭐ 杀整个进程组（负 PID）。ros2 launch 的子进程可能被 SIGSTOP 冻住，
        #    不响应 SIGINT/SIGTERM，只有 SIGKILL 能杀；单杀 launch 会留孤儿。
        kill -KILL -"$CAMERA_PID" 2>/dev/null || kill -KILL "$CAMERA_PID" 2>/dev/null || true
    fi
    # ⭐ 兜底：按父子关系杀残留
    if [ -n "$CAMERA_PID" ]; then
        pkill -KILL -P "$CAMERA_PID" 2>/dev/null || true
    fi
    if [ -n "$WATCHDOG_PID" ] && kill -0 "$WATCHDOG_PID" 2>/dev/null; then
        kill -TERM "$WATCHDOG_PID" 2>/dev/null || true
    fi
    [ -z "$CAMERA_PID" ] || wait "$CAMERA_PID" 2>/dev/null || true
    [ -z "$WATCHDOG_PID" ] || wait "$WATCHDOG_PID" 2>/dev/null || true
}

trap 'shutdown_all; exit 0' INT TERM
trap shutdown_all EXIT

# ════════════════════════════════════════════════════════
# ⭐⭐ 单实例保护
#
# 为什么需要：USB 相机是【独占设备】
#   两个 realsense2_camera_node 抢同一个 /dev/video0
#     ↓
#   两边都只能拿到残缺数据（实测 30Hz → 1.5Hz）
#     ↓
#   看门狗判定"停滞" → 无限重启
#
# 两道防线：
#   ① flock 文件锁：防两个【脚本】同时启动（服务 + 手动）
#   ② pgrep 检查：防【孤儿相机进程】（锁管不到的，比如手动 setsid 启的）
# ════════════════════════════════════════════════════════
LOCKFILE="/tmp/mini-realsense.lock"
exec 200>"$LOCKFILE"
if ! flock -n 200; then
    echo "[camera-supervisor] ⚠️ 已有 start_realsense.sh 实例在运行（锁: $LOCKFILE），本次放弃" >&2
    exit 0
fi

# ⭐ 检查孤儿相机进程（锁防不住的场景）
if pgrep -f '[r]ealsense2_camera_node' >/dev/null 2>&1; then
    echo "[camera-supervisor] ⚠️ 检测到已有 realsense2_camera_node 进程，放弃启动：" >&2
    pgrep -af '[r]ealsense2_camera_node' | head -3 | sed 's/^/    /' >&2
    echo "[camera-supervisor]    请先清理: pkill -9 -f '[r]ealsense2_camera_node'" >&2
    exit 0
fi

# ════════════════════════════════════════════════════════
# ⭐⭐ 设备存在性检查（学 brain 的 wait_host 模式）
#
# brain 的 start_lidar.sh 在起 launch 前先 wait_host 等雷达可达；
# 相机这边原本没有对应检查 —— 设备不在时看门狗每 36 秒判一次死，
# systemd 跟着重启，形成无限重启风暴（实测 304 次，日志占 journal 33.8%）。
#
# 阶段划分：
#   设备不在         → 最多等 60s 后退出 1，由 StartLimitBurst 兜底停手
#   设备在但数据不通  → 交给看门狗用 stall_timeout 判，不在这里处理
# ════════════════════════════════════════════════════════
CAMERA_USB_ID="${MINI_CAMERA_USB_ID:-8086:0b3a}"
CAMERA_USB_WAIT_TRIES="${MINI_CAMERA_USB_WAIT_TRIES:-30}"   # 30 × 2s = 60s

wait_usb() {
    local dev="$1" tries="${2:-30}" gap="${3:-2}" i
    [ -z "$dev" ] && return 0
    for ((i = 1; i <= tries; i++)); do
        if lsusb -d "$dev" >/dev/null 2>&1; then
            [ "$i" -le 1 ] || echo "[camera-supervisor] USB $dev 在第 $((i * gap))s 就绪"
            return 0
        fi
        sleep "$gap"
    done
    echo "[camera-supervisor] ❌ 等待 USB $dev 超时（$((tries * gap))s）" >&2
    echo "[camera-supervisor]    排查方向：" >&2
    echo "[camera-supervisor]      ① USB 线是否插好" >&2
    echo "[camera-supervisor]      ② VMware 是否已把 D435i 直通给本机" >&2
    if lsusb | grep -qi "8086"; then
        echo "[camera-supervisor]    当前 lsusb 中的 Intel 设备：" >&2
        lsusb | grep -i "8086" | sed 's/^/      /' >&2
    else
        echo "[camera-supervisor]    lsusb 中没有任何 Intel/RealSense 设备" >&2
    fi
    return 1
}

wait_usb "$CAMERA_USB_ID" "$CAMERA_USB_WAIT_TRIES" || exit 1

# ⭐ 启用 job control：后台任务获得独立进程组，关闭时可用 kill -TERM -PGID 杀整棵树
set -m

# ① 启动相机栈（mini_camera_real 的 launch：相机驱动 + 监控节点）
# ⭐ 不传 camera_namespace：厂商 launch 默认 camera_namespace=camera + camera_name=camera
#    话题前缀固定 /camera/camera/...（传了会变成 /camera/camera/camera/...）
ros2 launch mini_camera_real realsense_monitor.launch.py \
    color_profile:="$COLOR_PROFILE" \
    depth_profile:="$DEPTH_PROFILE" \
    target_fps:="$TARGET_FPS.0" \
    enable_depth:="$ENABLE_DEPTH" \
    enable_imu:="$ENABLE_IMU" \
    enable_infra:="$ENABLE_INFRA" \
    enable_sync:="$ENABLE_SYNC" &
CAMERA_PID=$!

# ② 启动看门狗（可关闭，调试用）
if [ "${MINI_CAMERA_WATCHDOG:-1}" != "0" ]; then
    if [ ! -f "$WATCHDOG" ]; then
        echo "❌ 找不到看门狗 $WATCHDOG" >&2
        exit 1
    fi
    python3 "$WATCHDOG" &
    WATCHDOG_PID=$!
else
    echo "⚠️  看门狗已禁用（MINI_CAMERA_WATCHDOG=0）"
fi

# 恢复 job control（避免影响 wait 语义）
set +m

# ③ ⭐ 等任意一个退出
set +e
if [ -n "$WATCHDOG_PID" ]; then
    wait -n "$CAMERA_PID" "$WATCHDOG_PID"
else
    wait "$CAMERA_PID"
fi
FIRST_STATUS=$?
set -e

if ! kill -0 "$CAMERA_PID" 2>/dev/null; then
    CAMERA_STATUS=$FIRST_STATUS
    # ⭐ 相机服务应常驻：即使"正常退出"也要重启
    [ "$CAMERA_STATUS" -ne 0 ] || CAMERA_STATUS=21
    echo "[camera-supervisor] 相机退出，status=$CAMERA_STATUS" >&2
    exit "$CAMERA_STATUS"
fi

echo "[camera-supervisor] 看门狗请求重启，status=$FIRST_STATUS" >&2
exit "$FIRST_STATUS"