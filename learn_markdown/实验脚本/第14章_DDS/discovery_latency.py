#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""discovery_latency.py —— 测 DDS 从节点启动到发现其他节点的耗时

对应第 14 章实验 14.2。

用法：
    python3 discovery_latency.py          # 默认最多等 8 秒
    python3 discovery_latency.py 15       # 最多等 15 秒

⭐ 为什么这个数有用？
   DDS 的发现是异步的（SPDP 周期心跳）。启动后立刻发消息可能对端还没发现你。
   知道大概耗时，才能决定"要不要在启动脚本里加等待"。
"""
import sys
import time

import rclpy
from rclpy.node import Node


def main():
    wait = float(sys.argv[1]) if len(sys.argv) > 1 else 8.0
    rclpy.init()
    n = Node('discovery_latency_probe')
    t0 = time.monotonic()
    found = None
    while time.monotonic() - t0 < wait:
        names = [x for x in n.get_node_names() if x != 'discovery_latency_probe']
        if names:
            found = (time.monotonic() - t0, names)
            break
        rclpy.spin_once(n, timeout_sec=0.02)

    print('ROS_DOMAIN_ID 相关环境:')
    import os
    for k in ('ROS_DOMAIN_ID', 'ROS_LOCALHOST_ONLY', 'RMW_IMPLEMENTATION'):
        print('  %-22s = %s' % (k, os.environ.get(k, '<未设置>')))
    try:
        from rclpy.utilities import get_rmw_implementation_identifier
        print('  %-22s = %s' % ('RMW（实际）', get_rmw_implementation_identifier()))
    except Exception:
        pass
    print()

    if found:
        dt, names = found
        print('首次发现耗时: %.3f s' % dt)
        print('发现到 %d 个节点: %s' % (len(names), ', '.join(sorted(names)[:6])))
    else:
        print('%.0f 秒内没有发现任何其他节点' % wait)
        print('排查顺序: 域号 -> 组播 -> ROS_LOCALHOST_ONLY -> RMW')

    n.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
