#!/usr/bin/env python3
"""可按 QoS 配置的订阅者。用法: --reliability reliable|best_effort"""
import sys
import time
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy, DurabilityPolicy, HistoryPolicy
from std_msgs.msg import String


def parse_arg(name, default):
    for i, a in enumerate(sys.argv):
        if a == "--" + name and i + 1 < len(sys.argv):
            return sys.argv[i + 1]
        if a.startswith("--" + name + "="):
            return a.split("=", 1)[1]
    return default


class QosSubscriber(Node):
    def __init__(self, reliability):
        super().__init__('qos_subscriber')

        policy = (ReliabilityPolicy.RELIABLE if reliability == "reliable"
                  else ReliabilityPolicy.BEST_EFFORT)
        qos = QoSProfile(
            reliability=policy,
            durability=DurabilityPolicy.VOLATILE,
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
        )
        self.sub = self.create_subscription(String, '/qos_demo', self.on_msg, qos)
        self.count = 0
        self.t0 = time.monotonic()
        self.get_logger().info("qos_subscriber 已启动 | 订阅者 Reliability=%s" % reliability.upper())
        # ⭐ 每秒报告收到多少
        self.create_timer(1.0, self.report)

    def on_msg(self, msg):
        self.count += 1

    def report(self):
        self.get_logger().info("已收到 %d 条" % self.count)


def main():
    rel = parse_arg("reliability", "reliable").lower()
    rclpy.init()
    node = QosSubscriber(rel)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()