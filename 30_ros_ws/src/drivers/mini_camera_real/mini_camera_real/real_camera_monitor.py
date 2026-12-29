#!/usr/bin/env python3
"""real_camera_monitor —— 真实相机监控节点

⭐ 这是"假数据 → 真数据"的闭环：
   第 11 章我们定义了 mini_camera_msgs/CameraStatus（帧率、丢帧、状态）
   当时用 camera_publisher 造假数据填充
   现在用**真实 D435i 图像**填充

核心逻辑：
  ① 订阅真实图像话题（默认 /camera/camera/color/image_raw）
  ② 从**消息 header.stamp** 计算真实帧间隔 → 检测丢帧
  ③ 用 1 秒滑动窗口算真实 fps
  ④ 1 Hz 发布 CameraStatus
"""
import time

import rclpy
from rclpy.executors import ExternalShutdownException
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image

from mini_camera_msgs.msg import CameraStatus


class RealCameraMonitor(Node):
    """监控真实相机：统计帧率、丢帧，发布 CameraStatus。"""

    def __init__(self):
        super().__init__('real_camera_monitor')

        # ══════════════════════════════════════════════
        # ① 参数
        # ══════════════════════════════════════════════
        self.declare_parameter('image_topic', '/camera/camera/color/image_raw')
        self.declare_parameter('target_fps', 30.0)
        self.declare_parameter('low_fps_ratio', 0.8)   # 低于目标 80% 判 DEGRADED
        self.declare_parameter('warmup_sec', 3.0)      # 预热期不判 DEGRADED
        # ⭐ 丢帧检测预热（秒）：D435i 自动曝光/增益收敛需要十几秒，
        #    这段时间的帧间隔抖动属正常现象，记进 dropped_frames 会污染统计
        self.declare_parameter('drop_warmup_sec', 15.0)

        self.image_topic = self.get_parameter('image_topic').value
        self.target_fps = float(self.get_parameter('target_fps').value)
        self.low_fps_ratio = float(self.get_parameter('low_fps_ratio').value)
        self.warmup_sec = float(self.get_parameter('warmup_sec').value)
        self.drop_warmup_sec = float(self.get_parameter('drop_warmup_sec').value)

        # ══════════════════════════════════════════════
        # ② 统计字段
        # ══════════════════════════════════════════════
        self.frame_count = 0
        self.dropped_frames = 0
        self._fps_window = []          # 最近 1 秒每帧的接收时刻
        self._last_stamp = None        # 上一帧的消息时间戳（秒）
        self._state = CameraStatus.STATE_STARTING
        self._reason = '等待第一帧'
        self._start_sec = time.monotonic()
        self._width = 0
        self._height = 0
        self._encoding = ''
        # ⭐ 丢帧检测预热：按【时间】不按帧数
        #    旧实现是前 10 帧（=0.33 s），挡不住自动曝光收敛；
        #    实测启动后前 5 分钟被记入 20 次伪丢帧，而稳定期 10 分钟只有 1 次。
        self._drop_ref_stamp = None    # 预热基准：首帧的相机时间戳（秒）
        self._stamp_offset_sec = None
        # ⭐ 时间戳偏差统计（第 12 章内容）
        self._stamp_offset_first = None
        self._stamp_offset_last = None

        # ══════════════════════════════════════════════
        # ③ 订阅真实图像（SensorDataQoS 通用；RELIALBE 发布者也能匹配）
        # ══════════════════════════════════════════════
        self.sub = self.create_subscription(
            Image, self.image_topic, self.on_image, qos_profile_sensor_data)

        # ④ 发布 CameraStatus（用我们自己的消息）
        self.status_pub = self.create_publisher(CameraStatus, '/camera/status', 10)
        self.status_timer = self.create_timer(1.0, self.publish_status)

        self.get_logger().info(
            'real_camera_monitor 已启动：监控 %s，目标 %.1f fps'
            % (self.image_topic, self.target_fps))

    # ══════════════════════════════════════════════════
    # 图像回调：更新统计
    # ══════════════════════════════════════════════════
    def on_image(self, msg):
        self.frame_count += 1
        self._width = msg.width
        self._height = msg.height
        self._encoding = msg.encoding

        # ⭐ 用**接收时刻**算 fps 窗口（反映实际到达速率）
        now = time.monotonic()
        self._fps_window.append(now)

        # ⭐⭐ 用**消息时间戳**检测丢帧（硬件时间戳超稳，实测 std=0.0066 ms）
        #    ⚠️ 启动后 drop_warmup_sec 秒内不判：这段是 AE/AGC 收敛期
        stamp = msg.header.stamp.sec + msg.header.stamp.nanosec / 1e9
        if self._drop_ref_stamp is None:
            self._drop_ref_stamp = stamp
        warm = (stamp - self._drop_ref_stamp) < self.drop_warmup_sec
        if self._last_stamp is not None and not warm:
            dt = stamp - self._last_stamp
            expected_dt = 1.0 / self.target_fps
            # 间隔超过 1.5 倍预期 → 中间丢了帧
            if dt > expected_dt * 1.5:
                missed = int(round(dt / expected_dt)) - 1
                if missed > 0:
                    self.dropped_frames += missed
        self._last_stamp = stamp

        # ⭐ 时间戳偏差（相机时间 vs 本地接收时间），第 12 章实验用
        wall = time.time()
        offset = wall - stamp
        if self._stamp_offset_first is None:
            self._stamp_offset_first = offset
        self._stamp_offset_last = offset

        if self.frame_count == 1:
            self.get_logger().info(
                '收到第一帧：%dx%d %s，镜头时间戳 %.3f，本地 %.3f，偏差 %.3f 秒'
                % (msg.width, msg.height, msg.encoding, stamp, wall, offset))

    # ══════════════════════════════════════════════════
    # 1 Hz 发布状态
    # ══════════════════════════════════════════════════
    def publish_status(self):
        if not rclpy.ok():
            return

        now = time.monotonic()
        cutoff = now - 1.0
        self._fps_window = [t for t in self._fps_window if t >= cutoff]
        actual_fps = float(len(self._fps_window))

        # ⭐ 状态判断（含预热期）
        elapsed = now - self._start_sec
        if self.frame_count == 0:
            self._state = CameraStatus.STATE_STARTING
            self._reason = '没有收到任何图像'
        elif elapsed < self.warmup_sec:
            self._state = CameraStatus.STATE_RUNNING
            self._reason = ''
        elif actual_fps < self.target_fps * self.low_fps_ratio:
            self._state = CameraStatus.STATE_DEGRADED
            self._reason = '实际 fps %.1f < 目标 %.1f' % (actual_fps, self.target_fps)
        else:
            self._state = CameraStatus.STATE_RUNNING
            self._reason = ''

        msg = CameraStatus()
        msg.stamp = self.get_clock().now().to_msg()
        msg.state = self._state
        msg.reason = self._reason
        msg.frame_count = self.frame_count
        msg.actual_fps = actual_fps
        msg.target_fps = self.target_fps
        msg.dropped_frames = self.dropped_frames
        msg.width = self._width
        msg.height = self._height
        msg.sequence = self.frame_count

        self.status_pub.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = RealCameraMonitor()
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