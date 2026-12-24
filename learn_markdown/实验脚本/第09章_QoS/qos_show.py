#!/usr/bin/env python3
"""对比几种 QoS 写法的实际值。"""
from rclpy.qos import (QoSProfile, ReliabilityPolicy, DurabilityPolicy,
                       HistoryPolicy, qos_profile_sensor_data,
                       qos_profile_services_default, qos_profile_parameters)


def show(name, q):
    print("  %-32s reliability=%-12s durability=%-16s history=%-11s depth=%s"
          % (name,
             q.reliability.name if hasattr(q.reliability, "name") else q.reliability,
             q.durability.name if hasattr(q.durability, "name") else q.durability,
             q.history.name if hasattr(q.history, "name") else q.history,
             q.depth))


print("=" * 100)
print("各种 QoS 写法的实际值")
print("=" * 100)
show("QoSProfile(depth=10)  [我们包里的等价]", QoSProfile(depth=10))
show("qos_profile_sensor_data", qos_profile_sensor_data)
show("qos_profile_services_default", qos_profile_services_default)
show("qos_profile_parameters", qos_profile_parameters)
show("显式 BEST_EFFORT + depth=10",
     QoSProfile(depth=10, reliability=ReliabilityPolicy.BEST_EFFORT))
show("显式 TRANSIENT_LOCAL + depth=10",
     QoSProfile(depth=10, durability=DurabilityPolicy.TRANSIENT_LOCAL))

print()
print("=" * 100)
print("结论")
print("=" * 100)
print("  create_publisher(Image, topic, 10)")
print("      ==  QoSProfile(depth=10)")
print("      ==  RELIABLE + VOLATILE + KEEP_LAST(10)     ← ⭐ 我们包的实际情况")
print()
print("  ⭐ 想用 BEST_EFFORT 必须显式写，或者直接用 qos_profile_sensor_data 预设")
print("  ⭐ QoSProfile 不允许空参（history/depth 必须有）")