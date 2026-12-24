#!/usr/bin/env python3
"""TCP vs UDP 对比测试：同一份数据，看两者的行为差异。"""
import socket
import threading
import time

HOST = "127.0.0.1"
TCP_PORT = 56200
UDP_PORT = 56201
N = 1000                     # 发 1000 条
PAYLOAD = b"X" * 1024        # 每条 1KB


def udp_server(results):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind((HOST, UDP_PORT))
    s.settimeout(3.0)
    got = 0
    t0 = time.monotonic()
    try:
        while True:
            data, _ = s.recvfrom(65535)
            got += 1
            if got == N:
                break
    except socket.timeout:
        pass
    results["udp_recv"] = got
    results["udp_time"] = time.monotonic() - t0
    s.close()


def tcp_server(results):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((HOST, TCP_PORT))
    s.listen(1)
    conn, _ = s.accept()
    got = 0
    t0 = time.monotonic()
    buf = b""
    while True:
        chunk = conn.recv(65535)
        if not chunk:
            break
        buf += chunk
        while len(buf) >= len(PAYLOAD):
            buf = buf[len(PAYLOAD):]
            got += 1
    results["tcp_recv"] = got
    results["tcp_time"] = time.monotonic() - t0
    conn.close()
    s.close()


def main():
    print("=" * 60)
    print("TCP vs UDP 对比（各发 %d 条 × %d 字节）" % (N, len(PAYLOAD)))
    print("=" * 60)

    # UDP 测试
    r1 = {}
    t = threading.Thread(target=udp_server, args=(r1,))
    t.start()
    time.sleep(0.3)
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    t0 = time.monotonic()
    for i in range(N):
        s.sendto(PAYLOAD, (HOST, UDP_PORT))
    send_t = time.monotonic() - t0
    s.close()
    t.join()
    print("\n【UDP】")
    print("  发送耗时: %.3f s" % send_t)
    print("  收到    : %d / %d" % (r1.get("udp_recv", 0), N))
    print("  接收耗时: %.3f s" % r1.get("udp_time", 0))
    print("  丢包    : %d  ⭐ UDP 不保证送达" % (N - r1.get("udp_recv", 0)))

    if r1.get("udp_time", 0) > 0:
        print("  吞吐    : %.2f MB/s" % (N * len(PAYLOAD) / r1["udp_time"] / 1e6))

    # TCP 测试
    r2 = {}
    t = threading.Thread(target=tcp_server, args=(r2,))
    t.start()
    time.sleep(0.3)
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.connect((HOST, TCP_PORT))
    t0 = time.monotonic()
    for i in range(N):
        s.sendall(PAYLOAD)
    s.shutdown(socket.SHUT_WR)
    send_t = time.monotonic() - t0
    t.join()
    s.close()
    print("\n【TCP】")
    print("  发送耗时: %.3f s" % send_t)
    print("  收到    : %d / %d" % (r2.get("tcp_recv", 0), N))
    print("  接收耗时: %.3f s" % r2.get("tcp_time", 0))
    print("  丢包    : %d  ⭐ TCP 保证送达" % (N - r2.get("tcp_recv", 0)))
    if r2.get("tcp_time", 0) > 0:
        print("  吞吐    : %.2f MB/s" % (N * len(PAYLOAD) / r2["tcp_time"] / 1e6))


if __name__ == "__main__":
    main()