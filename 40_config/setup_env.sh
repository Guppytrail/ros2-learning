#!/usr/bin/env bash
# ============================================
# setup_env.sh —— 统一环境入口
#
# ⭐ 用法（被 source，不是被执行的）：
#     source ~/mini_robot/40_config/setup_env.sh
#
# ⚠️ 不要在本文件里用 set -euo pipefail：
#    被 source 时会污染调用者的 shell
# ============================================

# ① 定位工程根（本文件在 40_config/ 下，上一级就是工程根）
export MINI_WS="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# ② 加载本机配置（IP / DDS 域）
if [ -f "$MINI_WS/40_config/host.env" ]; then
    source "$MINI_WS/40_config/host.env"
else
    echo "[env] ⚠️ 没找到 host.env" >&2
fi

# ③ ROS 基础环境
if [ -f /opt/ros/humble/setup.bash ]; then
    source /opt/ros/humble/setup.bash
fi

# ④ 工作区 overlay（如果已经编译过）
if [ -f "$MINI_WS/30_ros_ws/install/setup.bash" ]; then
    source "$MINI_WS/30_ros_ws/install/setup.bash"
fi

# ⑤ ⭐ DDS 域：外部没设（空或 0）就用 host.env 里的
#
#    ⭐ 为什么把 0 也当作"未设置"？
#       ROS 2 的默认域就是 0 —— 它通常意味着"没配过"，
#       这种情况应该用本机配置（host.env 里的 MINI_ROS_DOMAIN_ID）。
#
#    ⭐ 允许临时覆盖：
#       export ROS_DOMAIN_ID=88
#       source ~/mini_robot/40_config/setup_env.sh
case "${ROS_DOMAIN_ID-}" in
    ""|0) export ROS_DOMAIN_ID="$MINI_ROS_DOMAIN_ID" ;;
esac

# ⑥ PATH 加 50_scripts（这样能直接敲 build_ws.sh）
export PATH="$MINI_WS/50_scripts:$PATH"

echo "[env] MINI_WS=$MINI_WS"
echo "[env] ROS_DOMAIN_ID=$ROS_DOMAIN_ID"