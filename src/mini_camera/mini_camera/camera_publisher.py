import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image


class CameraNode(Node):
    """模拟相机：按 30 Hz 往 /camera/color/image_raw 发图像消息。"""

    def __init__(self):
        super().__init__('camera_publisher')

        # ① 创建发布者：消息类型 / 话题名 / 队列深度
        self.pub = self.create_publisher(Image, '/camera/color/image_raw', 10)

        # ② 创建定时器：每 1/30 秒调用一次 tick()
        self.timer = self.create_timer(1.0 / 30.0, self.tick)

        self.seq = 0
        self.get_logger().info('camera_publisher 已启动，30 Hz 发布 /camera/color/image_raw')

    def tick(self):
        """定时器回调：构造一条 Image 消息并发布。"""
        msg = Image()

        # ⭐ 关键：打时间戳（= 我们说的 time_domain: system）
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = 'camera_color_optical_frame'   # 坐标系标签

        # 图像元数据（用很小的尺寸，避免 Python 处理太慢）
        msg.height = 48
        msg.width = 64
        msg.encoding = 'rgb8'
        msg.step = 64 * 3
        msg.data = bytes(64 * 3 * 48)      # 假数据（全 0），约 9 KB

        self.pub.publish(msg)
        self.seq += 1


def main(args=None):
    rclpy.init(args=args)
    node = CameraNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
