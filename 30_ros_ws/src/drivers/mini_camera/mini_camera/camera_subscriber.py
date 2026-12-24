import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image


class CameraSubscriber(Node):
    """订阅相机图像，统计并打印接收情况。"""

    def __init__(self):
        super().__init__('camera_subscriber')

        # ⭐ 创建订阅者：消息类型 / 话题名 / 回调 / 队列深度
        self.sub = self.create_subscription(
            Image,
            '/camera/color/image_raw',   # ← 必须和发布者的话题名一致
            self.on_image,               # ← ⭐ 收到消息时调这个函数
            10,                          # 队列深度
        )
        self.count = 0
        self.get_logger().info('camera_subscriber 已启动，等待图像...')

    def on_image(self, msg):
        """⭐ 回调函数：每收到一帧就调用一次。"""
        self.count += 1
        # 每 30 帧打印一次（避免刷屏）
        if self.count % 30 == 0:
            st = msg.header.stamp
            self.get_logger().info(
                '收到 %d 帧 | stamp=%d.%09d | frame_id=%s | %dx%d'
                % (self.count, st.sec, st.nanosec,
                   msg.header.frame_id, msg.width, msg.height)
            )


def main(args=None):
    rclpy.init(args=args)
    node = CameraSubscriber()
    try:
        rclpy.spin(node)        # ⭐ 在这里等消息，收到就调 on_image
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
