#!/bin/sh
# ============================================
# realsense-iio-perm.sh —— 给 D435i 的 IMU 开写权限
#
# 背景：
#   D435i 的 IMU 经 USB HID 暴露为 kernel IIO 设备：
#     /sys/bus/iio/devices/iio:device0  name=accel_3d
#     /sys/bus/iio/devices/iio:device1  name=gyro_3d
#   librealsense 开启 IMU 时要写 scan_elements/*_en，这些 sysfs 属性
#   默认是 -rw-r--r-- root:root。相机服务以 ubuntu 用户 + video 组运行，
#   写入被拒 → 节点 SIGABRT（exit code -6）。
#
# 做法：
#   把 scan_elements/* 的属组改成 video、开组写权限。
#   服务已经带 SupplementaryGroups=video，改完即可直接读写。
#
# 注意：sysfs 属性不能用 udev 的 MODE= 设置（那只作用于设备节点），
#       必须在 add 事件里显式 chmod，所以用本脚本。
# ============================================
set -u
n=0
for d in /sys/bus/iio/devices/iio:device*; do
    [ -d "$d/scan_elements" ] || continue
    chgrp video "$d"/scan_elements/* 2>/dev/null || continue
    chmod g+rw  "$d"/scan_elements/* 2>/dev/null || continue
    n=$((n + 1))
done
[ "$n" -gt 0 ] && logger -t realsense-iio-perm "已放开 $n 个 IIO 设备的 scan_elements 权限"
exit 0
