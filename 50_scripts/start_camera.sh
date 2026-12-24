#!/usr/bin/env bash
# ============================================
# start_camera.sh —— 启动相机（监督者模式）
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS_ROOT="$HERE/.."

# ⭐ 加载环境（set +u 包住）
set +u
source /opt/ros/humble/setup.bash
source "$WS_ROOT/30_ros_ws/install/setup.bash"
set -u

# 后台启动相机
ros2 run mini_camera camera_publisher &
CAMERA_PID=$!
echo "[camera] 已启动 PID=$CAMERA_PID"

# ⭐ 优雅关闭：SIGINT → SIGTERM → SIGKILL
shutdown() {
    trap - INT TERM EXIT
    echo "[camera] 正在关闭..."
    if kill -0 "$CAMERA_PID" 2>/dev/null; then
        kill -INT "$CAMERA_PID" 2>/dev/null || true
        for _ in {1..50}; do
            kill -0 "$CAMERA_PID" 2>/dev/null || break
            sleep 0.1
        done
    fi
    if kill -0 "$CAMERA_PID" 2>/dev/null; then
        echo "[camera] SIGINT 无效，SIGTERM"
        kill -TERM "$CAMERA_PID" 2>/dev/null || true
        for _ in {1..20}; do
            kill -0 "$CAMERA_PID" 2>/dev/null || break
            sleep 0.1
        done
    fi
    if kill -0 "$CAMERA_PID" 2>/dev/null; then
        echo "[camera] SIGTERM 无效，SIGKILL"
        kill -KILL "$CAMERA_PID" 2>/dev/null || true
    fi
    wait "$CAMERA_PID" 2>/dev/null || true
    echo "[camera] 已关闭"
}

trap 'shutdown; exit 0' INT TERM
trap shutdown EXIT

wait "$CAMERA_PID"
