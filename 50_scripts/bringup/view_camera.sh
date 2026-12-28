#!/usr/bin/env bash
# ============================================
# view_camera.sh —— 打开 rqt 看真实相机图像
#
# 用法：
#   ./view_camera.sh                                   # 用上次记住的话题
#   ./view_camera.sh /camera/camera/depth/image_rect_raw   # 换话题
#
# ⭐⭐ 重要：为什么【不】把话题当命令行参数传给 rqt_image_view？
#
#   实测（2026-12-28）：
#     rqt_image_view <topic>   → 插件被"弹出"成独立窗口
#                                + rqt 主容器（空白）= 2 个窗口
#     rqt_image_view（不带参） → 插件停靠在容器内 = 1 个窗口 ✅
#
#   ⭐ 所以本脚本的做法：
#     ① 先改 rqt 配置文件里记住的话题
#     ② 再【不带参数】启动 → 单窗口 + 指定话题
#
#   配置文件：~/.config/ros.org/rqt_gui.ini
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

set +u
source "$HERE/../../40_config/setup_env.sh"
set -u

CFG="$MINI_WS/40_config/realsense.yaml"
TOPIC="${1:-/camera/camera/color/image_raw}"
RQT_INI="$HOME/.config/ros.org/rqt_gui.ini"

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

# ⭐⭐ 话题检查（带重试，首次 ros2 命令要启 daemon）
TOPIC_OK=0
for attempt in 1 2 3 4; do
    if timeout 12 ros2 topic list 2>/dev/null | grep -qx "$TOPIC"; then
        TOPIC_OK=1
        break
    fi
    [ "$attempt" -lt 4 ] && echo "    [等待 DDS 发现... $attempt/4]" >&2 && sleep 3
done

if [ "$TOPIC_OK" != "1" ]; then
    echo "" >&2
    echo "❌ 话题 $TOPIC 仍不存在（已重试 4 次）" >&2
    echo "   当前域 $ROS_DOMAIN_ID 能看到的话题：" >&2
    timeout 12 ros2 topic list 2>/dev/null | head -10 | sed 's/^/     /' >&2
    echo "" >&2
    echo "   排查：" >&2
    echo "     ① 相机服务:  systemctl status mini-realsense" >&2
    echo "     ② USB 设备:  lsusb | grep 8086" >&2
    echo "     ③ 域号:      grep ros_domain_id $CFG" >&2
    exit 1
fi

# ⭐⭐⭐ 关键：把话题写进 rqt 配置（而不是当命令行参数传）
#     这样 rqt 启动时会用保存的话题，且保持单窗口停靠
if [ -f "$RQT_INI" ]; then
    if grep -q 'plugin\\topic=' "$RQT_INI"; then
        sed -i "s|^\\\\(.*plugin\\\\\\\\topic=\\\\).*|\\\\1$TOPIC|" "$RQT_INI"
    fi
    echo ">>> 已更新 rqt 记住的话题"
else
    echo ">>> 首次运行（rqt 配置会在退出时生成）"
fi

echo ">>> 打开 rqt_image_view（单窗口模式）..."
# ⭐ 不带话题参数！否则插件会弹出成第二个窗口
exec ros2 run rqt_image_view rqt_image_view