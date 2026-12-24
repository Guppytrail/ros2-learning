#!/usr/bin/env python3
"""日志分级实验：演示 ROS 2 的 5 个日志级别 + 过滤。"""
import rclpy
from rclpy.node import Node


class LogDemo(Node):
    def __init__(self):
        super().__init__('log_demo')
        self.count = 0
        # 每 0.5 秒打一轮
        self.create_timer(0.5, self.tick)

    def tick(self):
        self.count += 1
        n = self.count
        # ⭐ 5 个级别，从轻到重
        self.get_logger().debug('这是 debug  %d（最详细，默认不显示）' % n)
        self.get_logger().info('这是 info   %d（常规消息）' % n)
        if n % 4 == 0:
            self.get_logger().warn('这是 warn   %d（要注意）' % n)
        if n % 8 == 0:
            self.get_logger().error('这是 error  %d（出错了）' % n)
        if n == 8:
            self.get_logger().fatal('这是 fatal  %d（致命，程序该退出了）' % n)


def main():
    rclpy.init()
    node = LogDemo()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()