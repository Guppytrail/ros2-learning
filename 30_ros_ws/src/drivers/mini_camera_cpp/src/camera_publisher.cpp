// 模拟相机：30 Hz 往 /camera/color/image_raw_cpp 发 Image
// 与 Python 版逻辑完全一致，用于对比定时器抖动
#include <chrono>
#include <memory>

#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/image.hpp"

class CameraPublisher : public rclcpp::Node
{
public:
  CameraPublisher()
  : Node("camera_publisher_cpp")
  {
    // ① 创建发布者：话题名 / 队列深度
    pub_ = this->create_publisher<sensor_msgs::msg::Image>(
      "/camera/color/image_raw_cpp", 10);

    // ② 创建定时器：1/30 秒
    timer_ = this->create_wall_timer(
      std::chrono::duration<double>(1.0 / 30.0),
      std::bind(&CameraPublisher::tick, this));

    RCLCPP_INFO(this->get_logger(),
      "camera_publisher_cpp 已启动，30 Hz 发布 /camera/color/image_raw_cpp");
  }

private:
  void tick()
  {
    auto msg = sensor_msgs::msg::Image();

    // ⭐ 打时间戳（对应 Python 的 self.get_clock().now().to_msg()）
    msg.header.stamp = this->now();
    msg.header.frame_id = "camera_color_optical_frame";

    msg.height = 48;
    msg.width = 64;
    msg.encoding = "rgb8";
    msg.step = 64 * 3;
    msg.data.resize(64 * 3 * 48, 0);   // 9 KB 假数据，和 Python 版同大小

    pub_->publish(msg);
    ++seq_;
  }

  rclcpp::Publisher<sensor_msgs::msg::Image>::SharedPtr pub_;
  rclcpp::TimerBase::SharedPtr timer_;
  uint64_t seq_ = 0;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<CameraPublisher>());
  rclcpp::shutdown();
  return 0;
}
