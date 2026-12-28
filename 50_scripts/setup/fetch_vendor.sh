#!/usr/bin/env bash
# ============================================
# fetch_vendor.sh —— 下载第三方源码
#
# ⭐ 为什么需要这个脚本？
#    第三方源码（厂商 SDK 的 ROS 封装）体积大（~94 MB），
#    不放进 git（见 .gitignore），但编译又需要它。
#    所以用脚本按**固定版本**重新下载。
#
# 用法：
#   ./fetch_vendor.sh              # 下载所有缺失的第三方源码
#   ./fetch_vendor.sh --check      # 只检查不下载
#
# ⭐ 版本锁定：改版本号 = 换 SDK 兼容范围
#    realsense-ros 4.59.2  →  要求 librealsense2 >= 2.59.0
# ============================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

set +u
source "$HERE/../../40_config/setup_env.sh"
set -u

# ⭐ 版本表：改这里就是升级
REALSENSE_ROS_VERSION="4.59.2"
REALSENSE_ROS_REPO="IntelRealSense/realsense-ros"

CHECK_ONLY=0
[ "${1:-}" = "--check" ] && CHECK_ONLY=1

DRIVERS_DIR="$MINI_WS/30_ros_ws/src/drivers"

fetch_tarball() {
    local repo="$1" version="$2" dest_name="$3"
    local dest="$DRIVERS_DIR/$dest_name"

    if [ -d "$dest" ]; then
        echo "  [跳过] $dest_name 已存在"
        return 0
    fi
    if [ "$CHECK_ONLY" = "1" ]; then
        echo "  [缺失] $dest_name (需要 $repo $version)"
        return 0
    fi

    echo "  [下载] $repo @ $version"
    local tmp="/tmp/vendor-$dest_name.tar.gz"
    curl -L --retry 3 --connect-timeout 30 \
        -o "$tmp" \
        "https://codeload.github.com/$repo/tar.gz/refs/tags/$version"
    tar xzf "$tmp" -C "$DRIVERS_DIR"
    mv "$DRIVERS_DIR/${dest_name}-$version" "$dest"
    rm -f "$tmp"
    echo "  [完成] $dest_name"
}

echo ">>> 第三方源码版本表:"
echo "    realsense-ros: $REALSENSE_ROS_VERSION (需要 librealsense2 >= 2.59.0)"
echo

echo ">>> 检查/下载:"
fetch_tarball "$REALSENSE_ROS_REPO" "$REALSENSE_ROS_VERSION" "realsense-ros"

echo
echo ">>> 完成"
echo "    ⭐ 编译前确认 SDK 版本匹配:"
echo "       dpkg -l ros-humble-librealsense2 | tail -1"