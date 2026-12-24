#!/usr/bin/env python3
# 演示「设备就是文件」
import os, stat as S

print("=== 1. 读 /dev/urandom（随机数设备）===")
with open("/dev/urandom", "rb") as f:
    print("  读到 16 字节:", f.read(16).hex())

print("=== 2. 读 /dev/zero（无限零字节）===")
with open("/dev/zero", "rb") as f:
    print("  读到 8 字节:", f.read(8).hex())

print("=== 3. 写 /dev/null（黑洞，写什么都消失）===")
with open("/dev/null", "wb") as f:
    n = f.write(b"hello world")
    print("  写入 %d 字节（不报错，但什么也没留下）" % n)

print("=== 4. 对比：读普通文件 ===")
with open("/etc/hostname", "rb") as f:
    print("  读到:", f.read().decode().strip())

print("=== 5. 设备文件的 stat 信息 ===")
st = os.stat("/dev/urandom")
print("  st_mode   = 0x%o" % st.st_mode)
print("  S_ISCHR   =", S.S_ISCHR(st.st_mode), "（是字符设备）")
print("  S_ISBLK   =", S.S_ISBLK(st.st_mode))
print("  major     =", os.major(st.st_rdev))
print("  minor     =", os.minor(st.st_rdev))

print("=== 6. 块设备对比 /dev/sda ===")
st2 = os.stat("/dev/sda")
print("  S_ISBLK   =", S.S_ISBLK(st2.st_mode), "（是块设备）")
print("  major     =", os.major(st2.st_rdev), " minor =", os.minor(st2.st_rdev))
