#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""精确测量话题抖动：订阅消息，用 monotonic 时钟算间隔，输出统计量。"""
import argparse
import statistics
import sys
import time

import rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data
from sensor_msgs.msg import Image


class Measurer(Node):
    def __init__(self, topic):
        super().__init__('jitter_measurer')
        self.samples = []
        self.create_subscription(Image, topic, self.cb, qos_profile_sensor_data)

    def cb(self, msg):
        self.samples.append((
            time.monotonic(),
            msg.header.stamp.sec * 1_000_000_000 + msg.header.stamp.nanosec,
        ))


def report(samples):
    n = len(samples)
    print("samples: %d" % n)
    if n < 10:
        print("ERROR: too few samples (%d)" % n)
        return
    recv = [s[0] for s in samples]
    stamp = [s[1] for s in samples]
    recv_iv = [recv[i+1] - recv[i] for i in range(n-1)]
    stamp_iv = [(stamp[i+1] - stamp[i]) / 1e9 for i in range(n-1)]

    def stats(name, iv):
        s = sorted(iv)
        print("%s:" % name)
        print("  mean    = %8.4f ms" % (statistics.mean(iv) * 1000))
        print("  stddev  = %8.4f ms" % (statistics.pstdev(iv) * 1000))
        print("  min     = %8.4f ms" % (min(iv) * 1000))
        print("  p50     = %8.4f ms" % (s[len(s)//2] * 1000))
        print("  p99     = %8.4f ms" % (s[int(len(s)*0.99)] * 1000))
        print("  max     = %8.4f ms" % (max(iv) * 1000))
        print("  jitter  = %8.4f ms  (max-min)" % ((max(iv) - min(iv)) * 1000))

    stats("recv_interval  (本机 monotonic)", recv_iv)
    print()
    stats("stamp_interval (header.stamp)  ", stamp_iv)
    print()
    print("effective_rate = %.3f Hz" % (1.0 / statistics.mean(recv_iv)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('topic')
    ap.add_argument('--duration', type=float, default=15.0)
    args = ap.parse_args()

    rclpy.init()
    node = Measurer(args.topic)
    end = time.monotonic() + args.duration
    try:
        while time.monotonic() < end:
            rclpy.spin_once(node, timeout_sec=0.1)
    except Exception as ex:
        print("spin error: %s" % ex)
    finally:
        report(node.samples)
        node.destroy_node()
        rclpy.shutdown()
        sys.stdout.flush()


if __name__ == '__main__':
    main()