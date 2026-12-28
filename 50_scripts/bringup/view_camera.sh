#!/usr/bin/env bash
# ============================================
# view_camera.sh —— 打开 rqt 看真实相机图像
#
# 用法：
#   ./view_camera.sh                                  # 看彩色图（默认）
#   ./view_camera.sh /camera/camera/depth/image_rect_raw   # 看深度图
#
# ⭐ 自动处理：
#   ① source 系统 + 工作区
#   ② 从 realsense.yaml 读 DDS 域（默认 42）
#   ③ 检查相机话题是否存在（不存在就提示）
#   ④ DISPLAY=:0 打开 rqt_image_view
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

set +u
source "$HERE/../../40_config/setup_env.sh"
set -u

CFG="$MINI_WS/40_config/realsense.yaml"
TOPIC="${1:-/camera/camera/color/image_raw}"

# ⭐ 从 YAML 读域号（和相机保持一致）
DOMAIN_ID=$(CFG_PATH="$CFG" python3 -c '
import os, yaml
print(yaml.safe_load(open(os.environ["CFG_PATH"]))["ros_domain_id"])
')
export ROS_DOMAIN_ID="${DOMAIN_ID:-42}"
export DISPLAY="${DISPLAY:-:0}"

echo ">>> 看图配置:"
echo "    域:   $ROS_DOMAIN_ID"
echo "    话题: $TOPIC"
echo "    显示: $DISPLAY"

# ⭐ 检查话题是否存在（相机没起来时给提示，而不是白开窗口）
if ! timeout 8 ros2 topic list 2>/dev/null | grep -qx "$TOPIC"; then
    echo "" >&2
    echo "❌ 话题 $TOPIC 不存在" >&2
    echo "   可能原因：" >&2
    echo "     ① 相机服务没起:  sudo systemctl status mini-realsense" >&2
    echo "     ② DDS 域不对:    当前 $ROS_DOMAIN_ID（检查 realsense.yaml）" >&2
    echo "     ③ USB 没连上:    lsusb | grep 8086" >&2
    exit 1
fi

echo ">>> 打开 rqt_image_view ..."
exec ros2 run rqt_image_view rqt_image_view "$TOPIC"