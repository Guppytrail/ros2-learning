#!/usr/bin/env python3
# 1 kHz 高频发布节点，用于调度敏感性实验
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image


class FastNode(Node):
    def __init__(self):
        super().__init__('fast_publisher')
        self.pub = self.create_publisher(Image, '/camera/fast/image_raw', 10)
        self.timer = self.create_timer(0.001, self.tick)   # ⭐ 1 ms = 1 kHz
        self.get_logger().info('fast_publisher 已启动，1000 Hz')

    def tick(self):
        msg = Image()
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'camera_color_optical_frame'
        msg.height = 1
        msg.width = 1
        msg.encoding = 'rgb8'
        msg.step = 3
        msg.data = bytes(3)
        self.pub.publish(msg)


def main():
    rclpy.init()
    try:
        rclpy.spin(FastNode())
    except KeyboardInterrupt:
        pass
    finally:
        rclpy.shutdown()


if __name__ == '__main__':
    main()