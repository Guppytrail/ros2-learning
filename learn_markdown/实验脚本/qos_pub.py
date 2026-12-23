#!/usr/bin/env python3
"""可按 QoS 配置的发布者。用法: --reliability reliable|best_effort"""
import sys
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


class QosPublisher(Node):
    def __init__(self, reliability):
        super().__init__('qos_publisher')

        policy = (ReliabilityPolicy.RELIABLE if reliability == "reliable"
                  else ReliabilityPolicy.BEST_EFFORT)
        qos = QoSProfile(
            reliability=policy,
            durability=DurabilityPolicy.VOLATILE,
            history=HistoryPolicy.KEEP_LAST,
            depth=10,
        )
        self.pub = self.create_publisher(String, '/qos_demo', qos)
        self.create_timer(0.2, self.tick)     # 5 Hz
        self.count = 0
        self.get_logger().info("qos_publisher 已启动 | 发布者 Reliability=%s" % reliability.upper())

    def tick(self):
        msg = String()
        msg.data = "hello-%d" % self.count
        self.count += 1
        self.pub.publish(msg)


def main():
    rel = parse_arg("reliability", "reliable").lower()
    rclpy.init()
    node = QosPublisher(rel)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()