#!/bin/sh
# ============================================
# install-udev.sh —— 安装 99-mini-realsense.rules（需要 root）
#
# 用法：
#   sudo ./install-udev.sh            # 安装
#   sudo ./install-udev.sh --check    # 只检查规则能否命中，不安装
#
# ⭐ 模板里的 @REATTACH@ 会被替换成本仓库的绝对路径，
#    所以换机器 / 换目录部署都不用改文件内容。
# ============================================
set -eu

HERE="$(cd "$(dirname "$0")" && pwd)"
TEMPLATE="$HERE/99-mini-realsense.rules.in"
TARGET="/etc/udev/rules.d/99-mini-realsense.rules"
REATTACH="$HERE/mini-realsense-reattach.sh"
IIOPERM="$HERE/realsense-iio-perm.sh"
RULE_TIMEOUT=180

log() { printf '%s\n' "$*"; }
die() { printf '❌ %s\n' "$*" >&2; exit 1; }

[ -f "$TEMPLATE" ] || die "找不到模板 $TEMPLATE"
[ -x "$REATTACH" ] || die "$REATTACH 不存在或不可执行（chmod 755）"
[ -x "$IIOPERM" ]  || die "$IIOPERM 不存在或不可执行（chmod 755）"

if [ "${1:-}" = "--check" ]; then
    log "【检查模式】不写 /etc"
else
    [ "$(id -u)" -eq 0 ] || die "需要 root：sudo $0"
fi

# ---------- 1. 找设备 ----------
DEVPATH=""
for d in /sys/bus/usb/devices/*/; do
    [ -f "$d/idVendor" ] || continue
    if [ "$(cat "$d/idVendor" 2>/dev/null)" = "8086" ] \
       && [ "$(cat "$d/idProduct" 2>/dev/null)" = "0b3a" ]; then
        DEVPATH="${d%/}"; break
    fi
done

# ---------- 2. 渲染 + 安装 ----------
if [ "${1:-}" != "--check" ]; then
    sed -e "s|@REATTACH@|$REATTACH|g" -e "s|@IIOPERM@|$IIOPERM|g" \
        "$TEMPLATE" > "$TARGET"
    chmod 644 "$TARGET"
    udevadm control --reload-rules
    log "✅ 已安装 $TARGET"
    log "   动作脚本: $REATTACH"
fi

# ---------- 3. 验证 ----------
if [ -z "$DEVPATH" ]; then
    log "⚠️ 当前未检测到 D435i，跳过 udevadm test（插上后再跑 --check）"
    exit 0
fi

log "设备 syspath: $DEVPATH"
if udevadm test --action=add "$DEVPATH" 2>&1 \
     | grep -q "mini-realsense-reattach.sh"; then
    log "✅ 规则命中验证通过"
else
    log "⚠️ 规则未命中，请检查 $TARGET"
    exit 1
fi
