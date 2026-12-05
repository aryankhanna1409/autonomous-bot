"""ros2 run auction_house_ros swarm_view --map clinic (wraps swarm_view.py)."""
import sys

from rclpy.utilities import remove_ros_args

from . import swarm_view


def main():
    sys.argv = remove_ros_args(sys.argv)
    swarm_view.main()
