#!/usr/bin/env python3
"""最小的 Action 客户端：发目标、收反馈、取结果。"""
import sys
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from example_interfaces.action import Fibonacci


class FibClient(Node):
    def __init__(self):
        super().__init__('fib_action_client')
        self._client = ActionClient(self, Fibonacci, 'fibonacci')

    def send_goal(self, order):
        self.get_logger().info('等待 action server...')
        self._client.wait_for_server()
        self.get_logger().info('已连接，发送目标 order=%d' % order)

        goal = Fibonacci.Goal()
        goal.order = order
        self._send_goal_future = self._client.send_goal_async(
            goal, feedback_callback=self.feedback_callback)
        self._send_goal_future.add_done_callback(self.goal_response_callback)

    def goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error('目标被拒绝')
            rclpy.shutdown()
            return
        self.get_logger().info('目标已被接受')
        self._get_result_future = goal_handle.get_result_async()
        self._get_result_future.add_done_callback(self.get_result_callback)

    def feedback_callback(self, feedback_msg):
        # ⭐ 每收到一次反馈就打印
        seq = feedback_msg.feedback.sequence
        self.get_logger().info('  收到反馈: %s' % list(seq))

    def get_result_callback(self, future):
        result = future.result().result
        self.get_logger().info('⭐ 最终结果: %s' % list(result.sequence))
        rclpy.shutdown()


def main():
    order = int(sys.argv[1]) if len(sys.argv) > 1 else 5
    rclpy.init()
    node = FibClient()
    node.send_goal(order)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()