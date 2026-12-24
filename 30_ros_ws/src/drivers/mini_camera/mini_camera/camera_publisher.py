import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_srvs.srv import Trigger          # ⭐ 新增：服务类型


class CameraNode(Node):
    """模拟相机：按 30 Hz 往 /camera/color/image_raw 发图像消息，并提供重置服务。"""

    def __init__(self):
        super().__init__('camera_publisher')

        # ① 创建发布者：消息类型 / 话题名 / 队列深度
        self.pub = self.create_publisher(Image, '/camera/color/image_raw', 10)

        # ② 创建定时器：每 1/30 秒调用一次 tick()
        self.timer = self.create_timer(1.0 / 30.0, self.tick)

        self.seq = 0

        # ③ ⭐ 创建服务：类型 / 服务名 / 回调
        self.srv = self.create_service(
            Trigger,
            '/camera_publisher/reset_counter',
            self.on_reset,
        )

        self.get_logger().info('camera_publisher 已启动，30 Hz 发布 /camera/color/image_raw')
        self.get_logger().info('服务已就绪：/camera_publisher/reset_counter')

    def tick(self):
        """定时器回调：构造一条 Image 消息并发布。"""
        # ⭐ 防御：shutdown 过程中定时器可能还会触发一次，
        #    此时 publish() 会因上下文失效抛 InvalidHandle/RCLError。
        if not rclpy.ok():
            return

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

    def on_reset(self, request, response):
        """⭐ 服务回调：收到 reset_counter 调用时执行。

        签名固定为 (request, response) -> response
        request 里是客户端的请求参数（Trigger 没有参数）
        response 里填返回值（success + message）
        """
        old = self.seq
        self.seq = 0
        response.success = True
        response.message = '计数器已重置（重置前 seq=%d）' % old
        self.get_logger().info('收到重置请求：seq %d -> 0' % old)
        return response


def main(args=None):
    rclpy.init(args=args)
    node = CameraNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, ExternalShutdownException):
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
