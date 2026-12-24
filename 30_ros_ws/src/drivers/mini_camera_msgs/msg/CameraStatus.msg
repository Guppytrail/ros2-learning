# 相机健康状态
# 方向：camera_publisher → 上层（诊断、看门狗、界面）
#
# ⭐ 设计原则（学 brain）：
#   不假装一切正常 —— 帧率掉了、丢帧了、状态异常，全部显式标出来。

# 运行状态
uint8 STATE_STARTING=0
uint8 STATE_RUNNING=1
uint8 STATE_DEGRADED=2      # 能跑但有问题（比如帧率掉了）
uint8 STATE_ERROR=3         # 不能跑

uint8 state

# 状态原因（给人看的短文本，正常时为空）
string reason

# 时间戳：数据采样时刻
builtin_interfaces/Time stamp

# 累计帧数（自节点启动）
uint64 frame_count

# 实际帧率（最近 1 秒统计）
float32 actual_fps

# 配置的目标帧率
float32 target_fps

# 丢帧数（实际帧数 < 目标帧数 的差值累计）
uint64 dropped_frames

# 图像尺寸
uint32 width
uint32 height

# 帧序号（每个 Image 消息的 header.seq 对应）
uint64 sequence