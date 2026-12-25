import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from sensor_msgs.msg import Image
from std_srvs.srv import Trigger

# ⭐ 第 11 章新增：使用自定义消息和服务
#    来自 mini_camera_msgs 包（依赖在 package.xml 里声明）
from mini_camera_msgs.msg import CameraStatus
from mini_camera_msgs.srv import ResetCamera


class CameraNode(Node):
    """模拟相机节点。

    功能：
      1. 按 fps 参数往 image_topic 发布 Image（假数据）
      2. ⭐ 1 Hz 往 /camera/status 发布 CameraStatus（健康状态）
      3. 旧服务 /camera_publisher/reset_counter（std_srvs/Trigger）—— 保留
      4. ⭐ 新服务 /camera/reset（mini_camera_msgs/ResetCamera）

    所有行为由参数控制，可用 launch 加载 YAML 或命令行覆盖。
    """

    def __init__(self):
        super().__init__('camera_publisher')

        # ══════════════════════════════════════════════════════════
        # ① 声明参数（用之前必须先声明）
        # ══════════════════════════════════════════════════════════
        self.declare_parameter('fps', 30.0)
        self.declare_parameter('width', 64)
        self.declare_parameter('height', 48)
        self.declare_parameter('frame_id', 'camera_color_optical_frame')
        self.declare_parameter('image_topic', '/camera/color/image_raw')

        # ② 读参数
        self.fps = self.get_parameter('fps').value
        self.width = self.get_parameter('width').value
        self.height = self.get_parameter('height').value
        self.frame_id = self.get_parameter('frame_id').value
        self.image_topic = self.get_parameter('image_topic').value

        # ══════════════════════════════════════════════════════════
        # ③ 统计字段（⭐ 状态发布的数据来源）
        # ══════════════════════════════════════════════════════════
        self.seq = 0                 # 帧序号（旧服务重置它）
        self.frame_count = 0         # 累计帧数（自启动，或自上次 RESTART）
        self.dropped_frames = 0      # 累计丢帧数
        self._fps_window = []        # 最近 1 秒内每帧的时间戳（算实际 fps）
        self._state = CameraStatus.STATE_STARTING
        self._reason = '节点启动中'
        # ⭐ 预热期起点：前 3 秒不判 DEGRADED
        #    原因：启动初期 _fps_window 还没攒满 1 秒，
        #    实际 fps 会短暂偏低，误判成丢帧会污染统计。
        self._start_sec = self.get_clock().now().nanoseconds / 1e9

        # ══════════════════════════════════════════════════════════
        # ④ 发布者
        # ══════════════════════════════════════════════════════════
        self.pub = self.create_publisher(Image, self.image_topic, 10)
        # ⭐ 状态话题：1 Hz 发布（不需要高频）
        self.status_pub = self.create_publisher(CameraStatus, '/camera/status', 10)

        # ══════════════════════════════════════════════════════════
        # ⑤ 定时器
        # ══════════════════════════════════════════════════════════
        self.timer = self.create_timer(1.0 / self.fps, self.tick)
        self.status_timer = self.create_timer(1.0, self.publish_status)

        # ══════════════════════════════════════════════════════════
        # ⑥ 服务（⭐ 新旧并存）
        # ══════════════════════════════════════════════════════════
        # 旧：std_srvs/Trigger（第 10 章的示例）
        self.srv = self.create_service(
            Trigger,
            '/camera_publisher/reset_counter',
            self.on_reset_counter,
        )
        # ⭐ 新：mini_camera_msgs/ResetCamera（第 11 章）
        self.reset_srv = self.create_service(
            ResetCamera,
            '/camera/reset',
            self.on_reset_camera,
        )

        # ══════════════════════════════════════════════════════════
        # ⑦ 启动日志（显示实际参数值）
        # ══════════════════════════════════════════════════════════
        self.get_logger().info(
            'camera_publisher 已启动：%.1f Hz, %dx%d, 话题 %s'
            % (self.fps, self.width, self.height, self.image_topic)
        )
        self.get_logger().info(
            '服务：/camera_publisher/reset_counter (Trigger), /camera/reset (ResetCamera)'
        )
        self.get_logger().info('状态话题：/camera/status（1 Hz）')

    # ══════════════════════════════════════════════════════════════
    # 定时器回调：发布图像 + 更新统计
    # ══════════════════════════════════════════════════════════════
    def tick(self):
        """定时器回调：构造一条 Image 消息并发布。"""
        # ⭐ 防御：shutdown 过程中定时器可能还会触发一次，
        #    此时 publish() 会因上下文失效抛 InvalidHandle/RCLError。
        if not rclpy.ok():
            return

        msg = Image()

        # 时间戳（time_domain: system，和 /camera/status 的 stamp 同源）
        msg.header.stamp = self.get_clock().now().to_msg()
        msg.header.frame_id = self.frame_id

        # 图像元数据（全部来自参数）
        msg.height = self.height
        msg.width = self.width
        msg.encoding = 'rgb8'
        msg.step = self.width * 3                    # 每行字节数 = 宽 × 3（rgb8）
        msg.data = bytes(msg.step * self.height)     # 假数据

        self.pub.publish(msg)

        # ⭐ 更新统计
        self.frame_count += 1
        self.seq += 1

        now_sec = self.get_clock().now().nanoseconds / 1e9
        self._fps_window.append(now_sec)

    # ══════════════════════════════════════════════════════════════
    # 状态发布：1 Hz
    # ══════════════════════════════════════════════════════════════
    def publish_status(self):
        """⭐ 1 Hz 发布相机健康状态（学 brain 的"诚实"设计）。

        诚实原则：
          - 实际 fps 低于目标 80% → 状态 DEGRADED，并写明原因
          - 丢帧数持续累计
          - 不假装一切正常
        """
        if not rclpy.ok():
            return

        now_sec = self.get_clock().now().nanoseconds / 1e9

        # 只保留最近 1 秒的时间戳
        cutoff = now_sec - 1.0
        self._fps_window = [t for t in self._fps_window if t >= cutoff]
        actual_fps = float(len(self._fps_window))

        # ⭐ 状态判断
        #    阶段 1（启动后 3 秒内）：预热期，一律 RUNNING，不统计丢帧
        #    阶段 2：正常判据 —— 实际 fps < 目标 80% 才算 DEGRADED
        elapsed = now_sec - self._start_sec
        if elapsed < 3.0:
            self._state = CameraStatus.STATE_RUNNING
            self._reason = ''
        elif actual_fps < self.fps * 0.8:
            self._state = CameraStatus.STATE_DEGRADED
            self._reason = '实际 fps %.1f < 目标 %.1f' % (actual_fps, self.fps)
            # 丢帧 = 这一秒少了多少帧
            self.dropped_frames += max(0, int(round(self.fps - actual_fps)))
        else:
            self._state = CameraStatus.STATE_RUNNING
            self._reason = ''

        msg = CameraStatus()
        msg.stamp = self.get_clock().now().to_msg()
        msg.state = self._state
        msg.reason = self._reason
        msg.frame_count = self.frame_count
        msg.actual_fps = actual_fps
        msg.target_fps = float(self.fps)
        msg.dropped_frames = self.dropped_frames
        msg.width = self.width
        msg.height = self.height
        msg.sequence = self.seq

        self.status_pub.publish(msg)

    # ══════════════════════════════════════════════════════════════
    # 服务回调：旧（std_srvs/Trigger）
    # ══════════════════════════════════════════════════════════════
    def on_reset_counter(self, request, response):
        """旧服务：只重置 seq 计数器（第 10 章的示例接口）。"""
        old = self.seq
        self.seq = 0
        response.success = True
        response.message = '计数器已重置（重置前 seq=%d）' % old
        self.get_logger().info('收到 reset_counter 请求：seq %d -> 0' % old)
        return response

    # ══════════════════════════════════════════════════════════════
    # 服务回调：新（mini_camera_msgs/ResetCamera）
    # ══════════════════════════════════════════════════════════════
    def on_reset_camera(self, request, response):
        """⭐ 新服务：ResetCamera

        mode = MODE_RESTART (0)      → 完全重启：计数清零 + 状态恢复 RUNNING
        mode = MODE_RECONFIGURE (1)  → 只清统计窗口，累计计数保留
        """
        old_frames = self.frame_count

        if request.mode == ResetCamera.Request.MODE_RESTART:
            self.frame_count = 0
            self.seq = 0
            self.dropped_frames = 0
            self._fps_window = []
            self._state = CameraStatus.STATE_RUNNING
            self._reason = ''
            # ⭐ 重置预热起点：重启后同样给 3 秒预热，避免立刻误判 DEGRADED
            self._start_sec = self.get_clock().now().nanoseconds / 1e9
            response.success = True
            response.message = 'MODE_RESTART：计数清零，状态恢复 RUNNING'

        elif request.mode == ResetCamera.Request.MODE_RECONFIGURE:
            # 只清统计窗口（下一轮 fps 重新算），累计计数保留
            self._fps_window = []
            response.success = True
            response.message = 'MODE_RECONFIGURE：统计窗口清空（累计计数保留）'

        else:
            response.success = False
            response.message = '未知 mode=%d（只支持 0=RESTART, 1=RECONFIGURE）' % request.mode

        response.previous_frames = old_frames
        self.get_logger().info(
            'ResetCamera: mode=%d, %s（重置前 frames=%d）'
            % (request.mode, response.message, old_frames)
        )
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
