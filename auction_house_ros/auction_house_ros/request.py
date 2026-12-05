"""ros2 run auction_house_ros request <destination>"""
import sys
import time

import rclpy
from std_msgs.msg import String


def main():
    args = rclpy.utilities.remove_ros_args(sys.argv)[1:]
    if len(args) != 1:
        sys.exit('usage: ros2 run auction_house_ros request <destination name or number>')
    rclpy.init()
    node = rclpy.create_node('auction_request')
    replies = []
    node.create_subscription(String, 'auction/result', lambda m: replies.append(m.data), 10)
    pub = node.create_publisher(String, 'auction/request', 10)
    start = time.monotonic()
    while (pub.get_subscription_count() == 0
           or node.count_publishers('auction/result') == 0):
        rclpy.spin_once(node, timeout_sec=0.1)
        if time.monotonic() - start > 15:
            sys.exit('auction node not found')
    end = time.monotonic() + 1.0  # let discovery finish in both directions
    while time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
    pub.publish(String(data=args[0]))
    end = time.monotonic() + 15
    while not replies and time.monotonic() < end:
        rclpy.spin_once(node, timeout_sec=0.1)
    print(replies[0] if replies else 'no reply from the auction node')
    node.destroy_node()
    rclpy.shutdown()
