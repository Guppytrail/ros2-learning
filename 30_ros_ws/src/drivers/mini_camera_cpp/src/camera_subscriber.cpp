// 订阅相机图像，统计并打印接收情况
#include <memory>

#include "rclcpp/rclcpp.hpp"
#include "sensor_msgs/msg/image.hpp"

class CameraSubscriber : public rclcpp::Node
{
public:
  CameraSubscriber()
  : Node("camera_subscriber_cpp")
  {
    // ⭐ 创建订阅者：话题名 / 队列深度 / 回调
    sub_ = this->create_subscription<sensor_msgs::msg::Image>(
      "/camera/color/image_raw_cpp", 10,
      std::bind(&CameraSubscriber::on_image, this, std::placeholders::_1));

    RCLCPP_INFO(this->get_logger(), "camera_subscriber_cpp 已启动，等待图像...");
  }

private:
  // ⭐ 回调函数：每收到一帧调用一次
  void on_image(const sensor_msgs::msg::Image::SharedPtr msg)
  {
    ++count_;
    if (count_ % 30 == 0) {
      RCLCPP_INFO(this->get_logger(),
        "收到 %lu 帧 | stamp=%d.%09u | frame_id=%s | %ux%u",
        count_,
        msg->header.stamp.sec,
        msg->header.stamp.nanosec,
        msg->header.frame_id.c_str(),
        msg->width, msg->height);
    }
  }

  rclcpp::Subscription<sensor_msgs::msg::Image>::SharedPtr sub_;
  uint64_t count_ = 0;
};

int main(int argc, char ** argv)
{
  rclcpp::init(argc, argv);
  rclcpp::spin(std::make_shared<CameraSubscriber>());
  rclcpp::shutdown();
  return 0;
}
