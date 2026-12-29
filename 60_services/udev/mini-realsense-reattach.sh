#!/bin/sh
# ============================================
# mini-realsense-reattach.sh —— 相机插入时拉起服务
#
# 调用方：/etc/udev/rules.d/99-mini-realsense.rules（由 install-udev.sh 安装）
# 触发条件：D435i（8086:0b3a）USB 设备被插入
#
# ⭐ 为什么需要 reset-failed？
#    相机被拔掉后，服务会因 StartLimitBurst=3 命中限流进入 failed 状态。
#    限流未清除时 systemctl start 会被拒绝，所以先 reset-failed。
#
# ⭐ 为什么用绝对路径？
#    udev 执行 RUN+= 时环境极简（无 PATH），必须全写绝对路径。
# ============================================
set -u

LOG_TAG="mini-realsense-udev"
SERVICE="mini-realsense.service"

/usr/bin/logger -t "$LOG_TAG" "检测到 D435i 插入，尝试拉起 $SERVICE"
/usr/bin/systemctl reset-failed "$SERVICE" 2>/dev/null || true

if /usr/bin/systemctl is-active --quiet "$SERVICE"; then
    /usr/bin/logger -t "$LOG_TAG" "$SERVICE 已在运行，无需操作"
    exit 0
fi

if /usr/bin/systemctl start "$SERVICE"; then
    /usr/bin/logger -t "$LOG_TAG" "$SERVICE 启动成功"
else
    /usr/bin/logger -t "$LOG_TAG" "$SERVICE 启动失败，请查 journalctl -u $SERVICE"
    exit 1
fi
