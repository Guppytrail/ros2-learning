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
elif [ "${1:-}" = "--profile" ]; then
    # ⭐ 新增：用 profile 构建
    PROFILE_NAME="${2:-dev}"
    PROFILE="$MINI_WS/10_system/profiles/${PROFILE_NAME}.json"

    if [ ! -f "$PROFILE" ]; then
        echo "❌ 找不到 profile: $PROFILE" >&2
        exit 1
    fi

    # ⭐ 用环境变量传给 python，避免引号问题
    BASE_PATHS=$(PROFILE_PATH="$PROFILE" MINI_WS="$MINI_WS" python3 -c '
import json, os
d = json.load(open(os.environ["PROFILE_PATH"]))
root = os.environ["MINI_WS"]
print(" ".join(os.path.join(root, p) for p in d["base_paths"]))
')
    TARGETS=$(PROFILE_PATH="$PROFILE" python3 -c '
import json, os
d = json.load(open(os.environ["PROFILE_PATH"]))
print(" ".join(d["targets"]))
')

    echo ">>> profile: $PROFILE_NAME"
    echo ">>> 扫描路径: $BASE_PATHS"
    echo ">>> 编译目标: $TARGETS"

    # ⭐ 注意：$BASE_PATHS 和 $TARGETS 不加引号，让它们展开成多个参数
    colcon build --symlink-install \
        --base-paths $BASE_PATHS \
        --packages-up-to $TARGETS
else
    echo ">>> 只编: $*"
    colcon build --symlink-install --packages-select "$@"
fi