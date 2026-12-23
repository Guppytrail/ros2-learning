#!/usr/bin/env python3
"""可配置 QoS 的订阅者（reliability + durability）。"""
import sys
import rclpy
from rclpy.node import Node
from rclpy.qos import (QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy)
from std_msgs.msg import String


def arg(name, default):
    for i, a in enumerate(sys.argv):
        if a == "--" + name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith("--" + name + "="):
            return a.split("=", 1)[1]
    return default


class Sub(Node):
    def __init__(self, rel, dur):
        super().__init__('qos_sub2')
        r = ReliabilityPolicy.RELIABLE if rel == "reliable" else ReliabilityPolicy.BEST_EFFORT
        d = DurabilityPolicy.TRANSIENT_LOCAL if dur == "transient_local" else DurabilityPolicy.VOLATILE
        qos = QoSProfile(reliability=r, durability=d,
                         history=HistoryPolicy.KEEP_LAST, depth=10)
        self.sub = self.create_subscription(String, '/qos_demo2', self.on_msg, qos)
        self.count = 0
        self.get_logger().info("qos_sub2 启动 | reliability=%s durability=%s" % (rel, dur))
        self.create_timer(1.0, self.report)

    def on_msg(self, m):
        self.count += 1

    def report(self):
        self.get_logger().info("已收到 %d 条" % self.count)


def main():
    rclpy.init()
    node = Sub(arg("reliability", "reliable"), arg("durability", "volatile"))
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()