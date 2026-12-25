#!/usr/bin/env bash
# ============================================
# start_realsense.sh —— 启动 RealSense D435i
#
# 用法：
#   ./start_realsense.sh           # 用 40_config/realsense.yaml 的配置
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

set +u
source "$HERE/../40_config/setup_env.sh"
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
ENABLE_DEPTH="$(read_cfg enable_depth)"

# ⭐ 域必须在 rclpy 初始化前设置
export ROS_DOMAIN_ID="${DOMAIN_ID:-42}"

echo ">>> RealSense 配置:"
echo "    域:        $ROS_DOMAIN_ID"
echo "    彩色:      $COLOR_PROFILE"
echo "    深度:      $ENABLE_DEPTH"

exec ros2 launch realsense2_camera rs_launch.py \
    enable_color:=true \
    enable_depth:="$ENABLE_DEPTH" \
    enable_infra1:=false \
    enable_infra2:=false \
    enable_gyro:=false \
    enable_accel:=false \
    enable_sync:=false \
    rgb_camera.color_profile:="$COLOR_PROFILE"