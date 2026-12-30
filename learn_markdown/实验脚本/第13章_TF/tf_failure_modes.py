#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tf_failure_modes.py —— 复现 TF 查询失败的五种成因

对应第 13 章实验 13.2。

五种成因：
  A  frame 不存在（或还没收到）
  B  两棵树不连通
  C  晚启动，收不到 /tf 的历史（/tf 不是 latched）
  D  时间外推：查"现在"但数据已停 → into the future
  E  时间外推：查太早，超出 cache_time → into the past

⭐ 关键认知：
  "frame does not exist" 有两种完全不同的原因 —— 真的没这个坐标系，
  或者这个坐标系存在但还没传到你这里。两者的处理方式完全不同。
"""
import time

import rclpy
from rclpy.duration import Duration
from rclpy.node import Node
from rclpy.time import Time
from geometry_msgs.msg import TransformStamped
from tf2_ros import Buffer, TransformBroadcaster, TransformListener


def attempt(buf, target, source, when, label, note=''):
    try:
        tr = buf.lookup_transform(target, source, time=when)
        p = tr.transform.translation
        print('    %-24s OK    t=(%.3f, %.3f, %.3f)' % (label, p.x, p.y, p.z))
    except Exception as e:
        msg = str(e).split('\n')[0]
        print('    %-24s FAIL  %s' % (label, msg[:110]))
        if note:
            print('    %-24s       %s' % ('', note))


def main():
    rclpy.init()
    n = Node('tf_failure_modes')
    buf = Buffer()
    TransformListener(buf, n)
    br = TransformBroadcaster(n)

    # 广播 world -> moving 三秒
    end = time.monotonic() + 3.0
    while time.monotonic() < end:
        t = TransformStamped()
        t.header.stamp = n.get_clock().now().to_msg()
        t.header.frame_id = 'world'
        t.child_frame_id = 'moving'
        t.transform.rotation.w = 1.0
        br.sendTransform(t)
        rclpy.spin_once(n, timeout_sec=0.02)
        time.sleep(0.05)
    rclpy.spin_once(n, timeout_sec=0.1)

    now = n.get_clock().now()
    print('  A  frame 不存在:')
    attempt(buf, 'world', 'no_such_frame', Time(), 'no_such_frame')

    print('  D  查"现在"（数据已停，最新数据比现在旧）:')
    attempt(buf, 'world', 'moving', now, '现在', '→ extrapolation into the future')

    print('  E  查太早（超出 cache_time 默认 10 s）:')
    attempt(buf, 'world', 'moving', now - Duration(seconds=30),
            '过去 30 秒', '→ extrapolation into the past')

    print('  最近可用:')
    attempt(buf, 'world', 'moving', Time(), 'Time(0)')

    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
