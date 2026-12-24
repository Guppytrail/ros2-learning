#!/usr/bin/env python3
"""诊断版：每轮打印 is_cancel_requested 的真实值。"""
import time
import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer
from rclpy.executors import MultiThreadedExecutor
from example_interfaces.action import Fibonacci


class FibServer(Node):
    def __init__(self):
        super().__init__('fib_action_server')
        self._action_server = ActionServer(self, Fibonacci, 'fibonacci', self.execute_callback)
        self.get_logger().info('诊断版 action server 已启动')

    def execute_callback(self, goal_handle):
        self.get_logger().info('收到目标 order=%d' % goal_handle.request.order)
        feedback = Fibonacci.Feedback()
        feedback.sequence = [0, 1]

        for i in range(1, goal_handle.request.order):
            feedback.sequence.append(feedback.sequence[i] + feedback.sequence[i - 1])
            goal_handle.publish_feedback(feedback)
            time.sleep(0.4)

            # ⭐ 每轮都打印 flag 的真实值（不再只检查，而是记录下来）
            flag = goal_handle.is_cancel_requested
            self.get_logger().info('  第%02d轮: is_cancel_requested=%s, is_active=%s'
                                   % (i, flag, goal_handle.is_active))
            if flag:
                goal_handle.canceled()
                self.get_logger().warn('⭐ 走取消分支！已算 %d 项' % len(feedback.sequence))
                r = Fibonacci.Result()
                r.sequence = feedback.sequence
                return r

        goal_handle.succeed()
        self.get_logger().info('走完成分支: %d 项' % len(feedback.sequence))
        r = Fibonacci.Result()
        r.sequence = feedback.sequence
        return r


def main():
    rclpy.init()
    node = FibServer()
    ex = MultiThreadedExecutor(num_threads=2)
    ex.add_node(node)
    try:
        ex.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()