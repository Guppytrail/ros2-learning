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
#   ③ 检查相机话题是否存在（带重试，因为首次 ros2 命令要启 daemon）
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

# ⭐⭐ 话题检查（带重试）
#    原因：第一次跑 ros2 命令要启 daemon + DDS 发现，单次 8 秒可能不够
TOPIC_OK=0
for attempt in 1 2 3 4; do
    if timeout 12 ros2 topic list 2>/dev/null | grep -qx "$TOPIC"; then
        TOPIC_OK=1
        break
    fi
    if [ "$attempt" -lt 4 ]; then
        echo "    [等待 DDS 发现... $attempt/4]" >&2
        sleep 3
    fi
done

if [ "$TOPIC_OK" != "1" ]; then
    echo "" >&2
    echo "❌ 话题 $TOPIC 仍不存在（已重试 4 次）" >&2
    echo "" >&2
    echo "   当前域 $ROS_DOMAIN_ID 能看到的话题：" >&2
    timeout 12 ros2 topic list 2>/dev/null | head -10 | sed 's/^/     /' >&2
    echo "" >&2
    echo "   排查：" >&2
    echo "     ① 相机服务:  systemctl status mini-realsense" >&2
    echo "     ② USB 设备:  lsusb | grep 8086" >&2
    echo "     ③ 域号:      grep ros_domain_id $CFG" >&2
    exit 1
fi

echo ">>> 话题正常，打开 rqt_image_view ..."
exec ros2 run rqt_image_view rqt_image_view "$TOPIC"