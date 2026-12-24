#!/usr/bin/env python3
"""最小的 Action 服务端：计算斐波那契数列。

动作 vs 服务的关键区别：
  · 服务：一次性请求-响应
  · 动作：目标(Goal) → 持续反馈(Feedback) → 最终结果(Result)，且可取消
"""
import time

import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer
from example_interfaces.action import Fibonacci


class FibServer(Node):
    def __init__(self):
        super().__init__('fib_action_server')
        self._action_server = ActionServer(
            self,
            Fibonacci,
            'fibonacci',                 # ⭐ 动作名
            self.execute_callback,       # ⭐ 执行回调
        )
        self.get_logger().info('fibonacci action server 已启动')
        self.get_logger().info('等待目标... (ros2 action send_goal /fibonacci ...)')

    def execute_callback(self, goal_handle):
        """⭐ 收到目标后调用。goal_handle 用来发反馈、判断是否被取消。"""
        self.get_logger().info('收到目标: order=%d' % goal_handle.request.order)

        feedback = Fibonacci.Feedback()
        feedback.sequence = [0, 1]

        for i in range(1, goal_handle.request.order):
            # ⭐ 每算一步就发一次反馈
            feedback.sequence.append(feedback.sequence[i] + feedback.sequence[i - 1])
            self.get_logger().info('  反馈: 第 %d 项 = %d' % (i, feedback.sequence[i]))
            goal_handle.publish_feedback(feedback)
            time.sleep(0.5)      # 故意慢一点，让客户端能观察到反馈

            # ⭐ 检查是否被取消
            if goal_handle.is_cancel_requested:
                goal_handle.canceled()
                self.get_logger().warn('目标被取消！')
                result = Fibonacci.Result()
                result.sequence = feedback.sequence
                return result

        goal_handle.succeed()
        result = Fibonacci.Result()
        result.sequence = feedback.sequence
        self.get_logger().info('完成: %s' % result.sequence)
        return result


def main():
    rclpy.init()
    node = FibServer()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()