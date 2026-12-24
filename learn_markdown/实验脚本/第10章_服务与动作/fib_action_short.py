#!/usr/bin/env python3
"""验证：period 很短时，取消能否生效？（模仿 brain 的写法）"""
import time
import rclpy
from rclpy.node import Node
from rclpy.action import ActionServer, CancelResponse, GoalResponse
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from example_interfaces.action import Fibonacci

PERIOD = 0.002      # ⭐ 2 ms（模仿 brain 的 rate_hz=500）


class FibServer(Node):
    def __init__(self):
        super().__init__('fib_action_server')
        self.cb_group = ReentrantCallbackGroup()
        self._server = ActionServer(
            self, Fibonacci, 'fibonacci', self.execute_callback,
            goal_callback=self.goal_callback,
            cancel_callback=self.cancel_callback,
            callback_group=self.cb_group,
        )
        self.get_logger().info('action server 已启动（period=%.3fs，模仿 brain）' % PERIOD)

    def goal_callback(self, req):
        return GoalResponse.ACCEPT

    def cancel_callback(self, _gh):
        self.get_logger().warn('⭐ cancel_callback 被调用')
        return CancelResponse.ACCEPT

    def execute_callback(self, goal_handle):
        """⭐ 每一步只 sleep 2ms，快速检查取消。"""
        feedback = Fibonacci.Feedback()
        feedback.sequence = [0, 1]
        n = goal_handle.request.order

        # ⭐ 用"总时长"控制，而不是"每轮长 sleep"
        total_rounds = int(12.0 / PERIOD)    # 跑 12 秒
        step = max(1, n // 100)              # 每 1% 推进一次进度

        for i in range(total_rounds):
            if goal_handle.is_cancel_requested:
                goal_handle.canceled()
                self.get_logger().warn('⭐⭐ 取消生效！')
                r = Fibonacci.Result(); r.sequence = [0, 1]
                return r
            # 推进一点计算
            if len(feedback.sequence) < n:
                k = len(feedback.sequence)
                feedback.sequence.append(feedback.sequence[k-1] + feedback.sequence[k-2])
                goal_handle.publish_feedback(feedback)
            time.sleep(PERIOD)

        goal_handle.succeed()
        self.get_logger().info('完成（没被取消）')
        r = Fibonacci.Result(); r.sequence = feedback.sequence
        return r


def main():
    rclpy.init()
    node = FibServer()
    ex = MultiThreadedExecutor(num_threads=2)      # ⭐ 和 brain 一样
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