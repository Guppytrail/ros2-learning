#!/usr/bin/env bash
# ============================================
# build_ws.sh —— ROS 2 工作区构建脚本
#
# 用法：
#   ./build_ws.sh                 # 全量构建
#   ./build_ws.sh mini_camera     # 只编指定包
#   ./build_ws.sh --clean         # 清理后重建
#   ./build_ws.sh --profile dev   # 用 profile 构建
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# ⭐ ROS 的 setup.bash 引用了未定义变量，source 前后要临时关/开 -u
set +u
source "$HERE/../40_config/setup_env.sh"
set -u

cd "$MINI_WS/30_ros_ws"

# ============================================
# ⭐ 辅助函数：从 PATH 类变量里移除指向本工作区的条目
#
# 为什么需要？
#   --clean 会 rm -rf install/，但当前 shell 的 AMENT_PREFIX_PATH
#   等变量里还记着旧的 install 路径。colcon 检查时会警告
#   "The path ... doesn't exist"。
#   所以 rm 之后要把这些旧路径从变量里摘掉。
# ============================================
drop_ws_paths() {
    local var="$1"
    local cur="${!var:-}"
    [ -z "$cur" ] && return 0
    local filtered
    # 按冒号切分 → 过滤掉以 $MINI_WS/ 开头的 → 重新拼成冒号分隔
    filtered=$(printf '%s\n' "$cur" | tr ':' '\n' | grep -v "^${MINI_WS}/" | paste -sd ':' - || true)
    export "$var"="$filtered"
}

if [ "$#" -eq 0 ]; then
    echo ">>> 全量构建"
    colcon build --symlink-install

elif [ "${1:-}" = "--clean" ]; then
    echo ">>> 清理后重建"
    rm -rf build install log
    # ⭐ 清理环境变量里的旧路径（消除 "path doesn't exist" 警告）
    drop_ws_paths AMENT_PREFIX_PATH
    drop_ws_paths CMAKE_PREFIX_PATH
    drop_ws_paths LD_LIBRARY_PATH
    drop_ws_paths PYTHONPATH
    drop_ws_paths COLCON_PREFIX_PATH
    colcon build --symlink-install

elif [ "${1:-}" = "--profile" ]; then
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

    colcon build --symlink-install \
        --base-paths $BASE_PATHS \
        --packages-up-to $TARGETS
else
    echo ">>> 只编: $*"
    colcon build --symlink-install --packages-select "$@"
fi