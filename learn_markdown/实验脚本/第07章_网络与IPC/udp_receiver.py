#!/usr/bin/env python3
"""UDP 接收端：每秒打印统计，并显示前几包内容。"""
import socket
import time

PORT = 56100
HOST = "0.0.0.0"

s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind((HOST, PORT))
s.settimeout(0.5)          # 超时，便于每秒打印统计

print("UDP 接收端已启动，监听 %s:%d" % (HOST, PORT))
print("等待数据... (Ctrl+C 退出)")
print()

count = 0
last_count = 0
last_print = time.monotonic()

try:
    while True:
        try:
            data, addr = s.recvfrom(65535)
            count += 1
            # 前 3 包 + 每 100 包，打印内容
            if count <= 3 or count % 100 == 0:
                print("  包#%-4d %3d 字节  来自 %s:%d  内容=%r"
                      % (count, len(data), addr[0], addr[1], data[:32]))
        except socket.timeout:
            pass

        # ⭐ 每秒打印一次速率统计
        now = time.monotonic()
        if now - last_print >= 1.0:
            rate = (count - last_count) / (now - last_print)
            print("  [统计] 累计 %d 包, 速率 %.1f 包/秒" % (count, rate))
            last_count = count
            last_print = now

except KeyboardInterrupt:
    print()
    print("共收到 %d 包" % count)
finally:
    s.close()