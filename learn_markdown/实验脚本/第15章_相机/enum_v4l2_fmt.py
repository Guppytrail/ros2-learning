#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""enum_v4l2_fmt.py —— 不依赖 v4l-utils，直接调 ioctl 枚举 V4L2 能力

对应第 15 章实验 15.1。

用法：
    python3 enum_v4l2_fmt.py            # 枚举所有 /dev/video*
    python3 enum_v4l2_fmt.py /dev/video2

⭐ 为什么用 ioctl 而不是 v4l2-ctl？
   v4l-utils 不是必装件。直接调 ioctl 能看到 V4L2 的原始结构，
   也能理解 v4l2-ctl 到底做了什么。

⭐ VIDIOC_ENUM_FMT 的命令号怎么来的？
   _IOWR('V', 2, struct v4l2_fmtdesc)
   dir=3(读|写) << 30 | size=64 << 16 | 'V'=0x56 << 8 | nr=2
   = 0xC0405602
   结构体 v4l2_fmtdesc:
     u32 index; u32 type; u32 flags; u8 description[32];
     u32 pixelformat; u32 mbus_code; u32 reserved[3]   → 64 字节
"""
import fcntl
import os
import struct
import sys

VIDIOC_ENUM_FMT = 0xC0405602
V4L2_BUF_TYPE_VIDEO_CAPTURE = 1


def fourcc(v):
    """把 32 位 pixelformat 还原成四字符码，如 'Z16 ' → 'Z16'"""
    return ''.join(chr((v >> s) & 0xFF) for s in (0, 8, 16, 24)).strip()


def enum_formats(dev):
    """返回 [(fourcc, description, is_compressed)]，失败返回 None"""
    try:
        fd = os.open(dev, os.O_RDWR | os.O_NONBLOCK)
    except OSError:
        return None

    out = []
    for idx in range(32):
        buf = bytearray(64)
        struct.pack_into('<I', buf, 0, idx)                          # index
        struct.pack_into('<I', buf, 4, V4L2_BUF_TYPE_VIDEO_CAPTURE)  # type
        try:
            fcntl.ioctl(fd, VIDIOC_ENUM_FMT, buf)
        except OSError:
            break
        desc = bytes(buf[12:44]).split(b'\0')[0].decode(errors='replace')
        flags = struct.unpack_from('<I', buf, 8)[0]
        pixfmt = struct.unpack_from('<I', buf, 44)[0]
        out.append((fourcc(pixfmt), desc, bool(flags & 1)))
    os.close(fd)
    return out


def main():
    devs = sys.argv[1:] or ['/dev/video%d' % i for i in range(16)]
    print('%-14s %-8s %s' % ('节点', '格式', '说明'))
    print('-' * 68)
    for dev in devs:
        if not os.path.exists(dev):
            continue
        fmts = enum_formats(dev)
        if fmts is None:
            print('%-14s (打不开，可能无权限或不是视频节点)' % dev)
            continue
        if not fmts:
            name_f = '/sys/class/video4linux/%s/name' % os.path.basename(dev)
            nm = open(name_f).read().strip() if os.path.exists(name_f) else '?'
            print('%-14s %-8s metadata 节点（不承载像素）  %s' % (dev, '-', nm[:28]))
            continue
        for cc, desc, comp in fmts:
            print('%-14s %-8s %s%s' % (dev, cc, desc, '  (压缩)' if comp else ''))


if __name__ == '__main__':
    main()
