#!/usr/bin/env python3
"""最简版 + 只加 cancel_callback（其他全默认）"""
import time
import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer, CancelResponse
from example_interfaces.action import Fibonacci


class FibServer(Node):
    def __init__(self):
        super().__init__('fib_action_server')
        self._server = ActionServer(
            self, Fibonacci, 'fibonacci', self.execute_callback,
            cancel_callback=self.cancel_callback,        # ⭐ 只加这一行
        )
        self.get_logger().info('最简版 action server（单线程 + 同步回调 + cancel_callback）')

    def cancel_callback(self, _gh):
        self.get_logger().warn('⭐ cancel_callback 被调用 → ACCEPT')
        return CancelResponse.ACCEPT

    def execute_callback(self, goal_handle):
        feedback = Fibonacci.Feedback()
        feedback.sequence = [0, 1]
        for i in range(1, 30):
            feedback.sequence.append(feedback.sequence[i] + feedback.sequence[i - 1])
            goal_handle.publish_feedback(feedback)
            time.sleep(0.4)                    # ⭐ 长 sleep
            if goal_handle.is_cancel_requested:
                goal_handle.canceled()
                self.get_logger().warn('⭐⭐ 取消生效！')
                r = Fibonacci.Result(); r.sequence = feedback.sequence
                return r
        goal_handle.succeed()
        self.get_logger().info('完成（没被取消）')
        r = Fibonacci.Result(); r.sequence = feedback.sequence
        return r


def main():
    rclpy.init()
    node = FibServer()
    try:
        rclpy.spin(node)          # ⭐ 默认单线程执行器
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()