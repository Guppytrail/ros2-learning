#!/usr/bin/env python3
"""测试 Action 取消：发长目标，2 秒后取消一次（不重复）。"""
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from example_interfaces.action import Fibonacci


class CancelTest(Node):
    def __init__(self):
        super().__init__('cancel_test')
        self.client = ActionClient(self, Fibonacci, 'fibonacci')
        self.goal_handle = None
        self.cancelled_once = False
        self.reported = 0

    def run(self):
        self.client.wait_for_server()
        self.get_logger().info('已连接，发送 order=30（正常需 15 秒）')
        goal = Fibonacci.Goal()
        goal.order = 30
        self.client.send_goal_async(goal, feedback_callback=self.fb).add_done_callback(self.on_goal)

    def on_goal(self, future):
        self.goal_handle = future.result()
        self.get_logger().info('目标已接受，2 秒后取消')
        # ⭐ 用一次性定时器（回调里自己 cancel）
        self.timer = self.create_timer(2.0, self.do_cancel)
        self.timer  # 保存引用

    def do_cancel(self):
        # ⭐ 只执行一次
        self.timer.cancel()
        if self.cancelled_once:
            return
        self.cancelled_once = True
        self.get_logger().warn('⭐ 发起取消')
        self.goal_handle.cancel_goal_async().add_done_callback(self.on_cancelled)

    def on_cancelled(self, future):
        self.get_logger().warn('取消请求已被服务端接受')
        self.goal_handle.get_result_async().add_done_callback(self.on_result)

    def fb(self, msg):
        self.reported += 1
        if self.reported <= 3:
            self.get_logger().info('  反馈 #%d: 长度 %d' % (self.reported, len(msg.feedback.sequence)))

    def on_result(self, future):
        r = future.result()
        self.get_logger().info('最终: 长度 %d, status=%d (4=CANCELED, 5=SUCCEEDED)'
                               % (len(r.result.sequence), r.status))
        rclpy.shutdown()


def main():
    rclpy.init()
    node = CancelTest()
    node.run()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()