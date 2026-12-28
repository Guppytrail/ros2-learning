#!/usr/bin/env python3
"""监视真实相机数据流，停滞时退出（非零码）触发 systemd 重启。

⭐ 设计来源：brain 的 50_scripts/bringup/camera_watchdog.py
   核心思想：
   - 进程活着 ≠ 数据在流。Restart=on-failure 只能发现"进程死了"，
     发现不了"进程活着但相机卡住"。
   - 本节点监视数据流，一旦停滞就 os._exit() 非零退出，
     由 systemd 的 Restart=on-failure 重启整个相机栈。

⚠️ 重要：订阅 CameraInfo 而不是 Image！
   订阅 Image 每秒要复制 9.2 MB/s（424x240@30）的 Python 内存，
   看门狗自己的负载会把图像话题拖慢，然后自己报警 —— 死循环。
   CameraInfo 每帧只有几百字节的内参，足够判断"有新帧"。
"""

import logging
import os
import signal
import sys
import time
from pathlib import Path

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import CameraInfo


# ⭐ 启动宽限：相机启动需要时间，这段时间内不判死
STARTUP_GRACE_SEC = float(os.environ.get("MINI_CAMERA_STARTUP_GRACE_SEC", "25"))
# ⭐ 停滞阈值：超过这么久没新帧/时间戳不推进，判定卡死
STALL_TIMEOUT_SEC = float(os.environ.get("MINI_CAMERA_STALL_TIMEOUT_SEC", "5"))
# ⭐ 退出码（非零，触发 systemd Restart=on-failure）
EXIT_STALL = 20


class CameraWatchdog(Node):
    """监视相机数据流是否真的在流动。"""

    def __init__(self, namespace: str, streams: list):
        super().__init__("mini_camera_watchdog")
        self.started = time.monotonic()

        # 每个流一份状态
        self.last_frame = {s: None for s in streams}           # 最后一次收到的单调时刻
        self.frame_count = {s: 0 for s in streams}
        self.last_header_stamp = {s: None for s in streams}    # 最后一条 header.stamp (ns)
        self.last_stamp_progress = {s: None for s in streams}  # header.stamp 最后一次"推进"的时刻

        for stream in streams:
            topic = "%s/%s/camera_info" % (namespace.rstrip("/"), stream)
            self.create_subscription(
                CameraInfo, topic,
                lambda msg, st=stream: self.record_frame(st, msg),
                qos_profile_sensor_data)
            logging.info("watchdog 监视: %s", topic)

        self.create_timer(1.0, self.check_streams)
        logging.info(
            "watchdog 启动: startup_grace=%.1fs stall_timeout=%.1fs "
            "header_stamp_progress_check=enabled",
            STARTUP_GRACE_SEC, STALL_TIMEOUT_SEC)

    def record_frame(self, stream: str, msg):
        now = time.monotonic()
        self.last_frame[stream] = now
        self.frame_count[stream] += 1

        stamp = msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec
        previous = self.last_header_stamp[stream]
        # ⭐ 要求 header.stamp 严格递增：
        #    重复帧、乱序帧不能刷新"推进"计时器，否则卡死也看起来正常
        if previous is None or stamp > previous:
            self.last_header_stamp[stream] = stamp
            self.last_stamp_progress[stream] = now

    def check_streams(self):
        now = time.monotonic()

        # 第 1 层：启动宽限期内不判
        if now - self.started <= STARTUP_GRACE_SEC:
            return

        failed = []
        for stream, stamp in self.last_frame.items():
            age = None if stamp is None else now - stamp

            # 第 2 层：从没收到 / 超过阈值没收到
            if age is None or age > STALL_TIMEOUT_SEC:
                failed.append(
                    "%s=never" % stream if age is None else "%s=%.1fs" % (stream, age))
                continue

            # 第 3 层：⭐ 收到了，但时间戳不推进（僵尸帧）
            progress = self.last_stamp_progress[stream]
            if progress is not None and now - progress > STALL_TIMEOUT_SEC:
                failed.append(
                    "%s=timestamp_stalled(%.1fs, header_stamp_ns=%d)"
                    % (stream, now - progress, self.last_header_stamp[stream]))

        if not failed:
            return

        logging.critical(
            "相机数据流停滞: %s; frame_count=%s; 请求 systemd 重启",
            ", ".join(failed), self.frame_count)
        for handler in logging.getLogger().handlers:
            handler.flush()
        # ⭐ 非零退出 → systemd Restart=on-failure → 重启整个服务
        os._exit(EXIT_STALL)


def main():
    ns = os.environ.get("MINI_CAMERA_NAMESPACE", "/camera/camera")
    streams_raw = os.environ.get("MINI_CAMERA_WATCH_STREAMS", "color")
    streams = [s.strip() for s in streams_raw.split(",") if s.strip()]

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
        handlers=[logging.StreamHandler()],
    )

    rclpy.init()
    node = CameraWatchdog(ns, streams)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()