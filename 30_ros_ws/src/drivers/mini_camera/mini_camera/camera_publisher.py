import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_srvs.srv import Trigger


class CameraNode(Node):
    """模拟相机：按 fps 参数往 image_topic 发布图像消息，并提供计数器重置服务。

    所有行为（帧率、尺寸、话题名、坐标系）都由参数控制，
    可以用命令行覆盖：ros2 run ... --ros-args -p fps:=10.0 -p width:=128
    """

    def __init__(self):
        super().__init__('camera_publisher')

        # ⭐ ① 声明参数（用之前必须先声明）
        self.declare_parameter('fps', 30.0)
        self.declare_parameter('width', 64)
        self.declare_parameter('height', 48)
        self.declare_parameter('frame_id', 'camera_color_optical_frame')
        self.declare_parameter('image_topic', '/camera/color/image_raw')

        # ⭐ ② 读参数
        self.fps = self.get_parameter('fps').value
        self.width = self.get_parameter('width').value
        self.height = self.get_parameter('height').value
        self.frame_id = self.get_parameter('frame_id').value
        self.image_topic = self.get_parameter('image_topic').value

        # ③ 用参数创建发布者
        self.pub = self.create_publisher(Image, self.image_topic, 10)

        # ④ 用参数创建定时器（周期 = 1/fps）
        self.timer = self.create_timer(1.0 / self.fps, self.tick)

        self.seq = 0

        # ⑤ 创建服务：类型 / 服务名 / 回调
        self.srv = self.create_service(
            Trigger,
            '/camera_publisher/reset_counter',
            self.on_reset,
        )

        # ⭐ ⑥ 日志显示实际参数值（方便验证参数覆盖是否生效）
        self.get_logger().info(
            'camera_publisher 已启动：%.1f Hz, %dx%d, 话题 %s'
            % (self.fps, self.width, self.height, self.image_topic)
        )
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
        msg.header.frame_id = self.frame_id

        # 图像元数据（全部来自参数）
        msg.height = self.height
        msg.width = self.width
        msg.encoding = 'rgb8'
        msg.step = self.width * 3                          # 每行字节数 = 宽 × 3（rgb8）
        msg.data = bytes(msg.step * self.height)           # ⭐ 用 msg.step（消息字段），不是 self.step

        self.pub.publish(msg)
        self.seq += 1

    def on_reset(self, request, response):
        """服务回调：收到 reset_counter 调用时执行。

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