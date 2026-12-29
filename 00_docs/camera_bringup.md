# 相机启动链

从 `systemctl start` 到出第一帧，中间有 5 个环节。任何一个环节的判断写错，
表现都是同一句话：**"相机没数据"**。本文把每个环节的职责和失败模式写清楚。

## 一、全链路

```text
systemd (mini-realsense.service)
   │  ExecStart
   ▼
start_realsense.sh                    ← 监督者：编排 + 兜底
   ├─ 读 40_config/realsense.yaml     配置源头
   ├─ 防线①：配置文件存在？
   ├─ 防线②：flock 单实例锁
   ├─ 防线③：孤儿进程检查
   ├─ 防线④：USB 设备存在？（wait_usb，最多等 60 s）
   ├─ ros2 launch realsense_monitor.launch.py
   │     ├─ realsense2_camera_node  （厂商驱动）
   │     └─ real_camera_monitor     （自写，发 CameraStatus）
   ├─ camera_watchdog.py            （数据流停滞检测）
   └─ wait -n ：任一退出 → 脚本退出 → systemd 重启整个栈
```

## 二、四道防线

| # | 防线 | 在哪 | 防什么 | 失败时 |
|---|---|---|---|---|
| ① | 配置存在 | `start_realsense.sh:33` | YAML 缺失导致参数为空 | `exit 1`，日志明确 |
| ② | 单实例锁 `flock` | `start_realsense.sh:135` | 服务与手动启动同时抢设备 | `exit 0`（放弃，不算失败） |
| ③ | 孤儿进程 `pgrep` | `start_realsense.sh:141` | 锁管不到的残留 `realsense2_camera_node` | `exit 0` |
| ④ | USB 设备存在 `wait_usb` | `start_realsense.sh:185` | 相机未插 / VMware 未直通 | 等 60 s 后 `exit 1` |

> **注意（防线③的已知缺陷）**：`pgrep -f '[r]ealsense2_camera_node'` 匹配的是**整条命令行**。
> 任何命令行里含这个字符串的进程都会被命中 —— 例如一个正在跑
> `pgrep -af "realsense2_camera_node"` 的诊断脚本，会让本服务误判并放弃启动
> （表现为服务 `inactive` 且没有任何报错）。
> 根治办法是把匹配收紧到真实启动命令：
> `pgrep -f '/realsense2_camera/realsense2_camera_node --ros-args'`。

## 三、退出码约定

| 退出码 | 含义 | systemd 行为 |
|---|---|---|
| `0` | 主动放弃（已有实例在跑） | 不重启 |
| `1` | 配置缺失 / 设备不存在 | `Restart=on-failure` → 重启（受限流约束） |
| `20` | `EXIT_STALL`：看门狗判定数据流停滞 | 重启 |
| `21` | launch 干净退出（被强制转成非零） | 重启 |
| `-6` | SIGABRT：驱动内部异常（如 IMU 权限失败） | 重启 |

**关键设计**：launch 即使正常退出（0）也要转成 21 —— 相机服务应常驻，
"正常退出"必然意味着不该停。

## 四、systemd 参数

```ini
Restart=on-failure
RestartSec=5
StartLimitIntervalSec=300
StartLimitBurst=3
```

**限流参数的算式（必须满足）**：

```text
Burst × 单轮耗时 < StartLimitIntervalSec
设备不在时单轮 = wait_usb 60s + RestartSec 5s ≈ 65s
3 × 65s = 195s < 300s     ✅ 能触发
```

> 历史教训：旧值 `Burst=10` + 单轮 36s → 300 秒内最多 8 轮 < 10，阈值永远达不到。
> 实测 304 次重启、`start-limit-hit` 命中 **0** 次、日志 15964 行占 journal 33.8%。
> **阈值不跟着实际周期算，保护就是形同虚设。**

## 五、udev 自愈

加了设备检查 + 限流之后，相机拔掉时服务会停手（这是对的），代价是插上后不自动恢复。
`60_services/udev/` 补上这一环：

| 文件 | 作用 |
|---|---|
| `99-mini-realsense.rules.in` | 规则模板（`@REATTACH@` / `@IIOPERM@` 占位符，换目录部署不用改） |
| `mini-realsense-reattach.sh` | USB 插入 → `reset-failed` + `start`（幂等） |
| `realsense-iio-perm.sh` | IIO `scan_elements/*` 改属组 `video` + 组写权限（IMU 用） |
| `install-udev.sh` | 渲染模板 → 安装 → `reload-rules` → 自动 `udevadm test` 验证命中 |

安装：`sudo 60_services/udev/install-udev.sh`

## 六、故障排查对照

| 现象 | 大概率原因 | 查什么 |
|---|---|---|
| 服务 `inactive`，无报错 | 防线②③ 命中 | `journalctl` 搜「放弃启动」 |
| 反复重启，日志刷屏 | 限流参数不生效 | `systemctl show -p StartLimitBurst`；日志里 `start-limit-hit` 次数 |
| `No RealSense device found` | 相机未插 / 直通未接 | `lsusb \| grep 8086`；VMware 可移动设备 |
| `Permission denied ... scan_elements` | IMU 的 IIO 权限 | `ls -l /sys/bus/iio/devices/iio:device*/scan_elements/*_en` |
| `Hid device is busy!` 后 `USB disconnect` | HID 接口冲突（VM 已知问题） | 关掉 `enable_imu` |
| 出帧但 `CameraStatus.state=2` | 帧率掉到目标 80% 以下 | 看 `actual_fps` 与 USB 带宽 |
