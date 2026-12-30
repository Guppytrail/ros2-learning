#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tf_dump_tree.py —— 列出 /tf_static 与 /tf 里的全部变换，拼成一棵树

对应第 13 章实验 13.1。

用法：
    python3 tf_dump_tree.py            # 默认 3 秒
    python3 tf_dump_tree.py 5

⭐ 为什么要自己拼树？
   tf2_echo 只能查一对坐标系；view_frames 依赖 graphviz。
   自己遍历一遍能看清"父子关系"和"树是否连通"。
"""
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, DurabilityPolicy, ReliabilityPolicy
from tf2_msgs.msg import TFMessage


def collect(seconds):
    rclpy.init()
    n = Node('tf_dump_tree')

    static, dynamic = [], []

    # /tf_static 是 latched（transient_local），晚启动也能收到历史
    q_static = QoSProfile(depth=10,
                          durability=DurabilityPolicy.TRANSIENT_LOCAL,
                          reliability=ReliabilityPolicy.RELIABLE)
    n.create_subscription(TFMessage, '/tf_static',
                          lambda m: static.extend(m.transforms), q_static)
    # /tf 不是 latched，只能收到订阅之后的新数据
    n.create_subscription(TFMessage, '/tf',
                          lambda m: dynamic.extend(m.transforms), 10)

    end = time.monotonic() + seconds
    while time.monotonic() < end:
        rclpy.spin_once(n, timeout_sec=0.05)
    n.destroy_node()
    rclpy.shutdown()
    return static, dynamic


def show(kind, items):
    seen = {}
    for tr in items:
        seen[(tr.header.frame_id, tr.child_frame_id)] = tr
    print('  [%s] %d 个唯一变换' % (kind, len(seen)))
    for (p, c), tr in seen.items():
        t = tr.transform.translation
        print('    %-30s -> %-32s  t=(%+.4f, %+.4f, %+.4f)'
              % (p, c, t.x, t.y, t.z))
    return seen


def tree(seen):
    """以 children 建邻接，找根"""
    children = {}
    parents = set()
    for (p, c) in seen:
        children.setdefault(p, []).append(c)
        parents.add(c)
    roots = [p for p in children if p not in parents]
    print('  根节点（无父）: %s' % (', '.join(roots) if roots else '(无，可能存在环)'))
    print('  树:')
    for r in roots:
        def walk(node, depth):
            print('    ' + '  ' * depth + node)
            for ch in sorted(children.get(node, [])):
                walk(ch, depth + 1)
        walk(r, 0)


if __name__ == '__main__':
    secs = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
    static, dynamic = collect(secs)
    s_map = show('tf_static', static)
    d_map = show('tf', dynamic)
    print()
    all_map = dict(s_map)
    all_map.update(d_map)
    if all_map:
        tree(all_map)
    else:
        print('  没有收到任何 TF —— 检查 ROS_DOMAIN_ID 与是否有节点在发布')
