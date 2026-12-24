#!/usr/bin/env python3
"""UDP 发送端：按固定频率发包，模拟雷达。"""
import socket
import time

TARGET = ("127.0.0.1", 56100)
RATE = 10            # 每秒 10 个包
DURATION = 5         # 发 5 秒

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)   # UDP
print("UDP 发送端：目标 %s:%d，频率 %d Hz，持续 %d 秒"
      % (TARGET[0], TARGET[1], RATE, DURATION))

n = 0
start = time.monotonic()
while time.monotonic() - start < DURATION:
    msg = b"HELLO-%04d" % n          # 简单负载
    s.sendto(msg, TARGET)            # 发送
    n += 1
    time.sleep(1.0 / RATE)

print("发送完成：共 %d 包，耗时 %.1fs" % (n, time.monotonic() - start))
s.close()