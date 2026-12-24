#!/usr/bin/env bash
# ============================================
# build_ws.sh —— ROS 2 工作区构建脚本
#
# 用法：
#   ./build_ws.sh                 # 全量构建
#   ./build_ws.sh mini_camera     # 只编指定包
#   ./build_ws.sh --clean         # 清理后重建
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WS_ROOT="$HERE/.."

# ⭐ 关键：ROS 的 setup.bash 引用了未定义变量（AMENT_TRACE_SETUP_FILES 等），
#    在 set -u 下会报 "unbound variable"。所以 source 前后要临时关/开 -u。
set +u
source "$HERE/../40_config/setup_env.sh"
set -u

cd "$MINI_WS/30_ros_ws"

if [ "$#" -eq 0 ]; then
    echo ">>> 全量构建"
    colcon build --symlink-install
elif [ "${1:-}" = "--clean" ]; then
    echo ">>> 清理后重建"
    rm -rf build install log
    colcon build --symlink-install
else
    echo ">>> 只编: $*"
    colcon build --symlink-install --packages-select "$@"
fi