"""ROS 2 auction coordinator.

Subscribes  /auction/request  (std_msgs/String)  destination name or number
Publishes   /auction/result   (std_msgs/String)  JSON: winner, bids, acceptance
Dispatches the winner with Open-RMF's direct robot_task_request, which is what
`dispatch_go_to_place -F <fleet> -R <winner>` sends.
"""
import json
import time
import uuid

import rclpy
from rclpy.clock import Clock, ClockType
from rclpy.node import Node
from rclpy.qos import QoSDurabilityPolicy, QoSProfile, QoSReliabilityPolicy
from rmf_task_msgs.msg import ApiRequest, ApiResponse
from std_msgs.msg import String

from .core import AuctionHouse


class AuctionNode(Node):

    def __init__(self):
        super().__init__('auction_house')
        map_name = self.declare_parameter('map', 'office').value
        robots = self.declare_parameter('robots', '').value  # comma separated, '' = all
        self.house = AuctionHouse(map_name, [r for r in robots.split(',') if r] or None)
        self.pending = {}  # request_id -> result message
        self.sent = {}  # request_id -> wall time of dispatch
        qos = QoSProfile(depth=100, reliability=QoSReliabilityPolicy.RELIABLE,
                         durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)
        self.api = self.create_publisher(ApiRequest, 'task_api_requests', qos)
        self.results = self.create_publisher(String, 'auction/result', 10)
        self.create_subscription(ApiResponse, 'task_api_responses', self.on_response, qos)
        self.create_subscription(String, 'auction/request', self.on_request, 10)
        self.create_timer(1.0, self.expire, clock=Clock(clock_type=ClockType.STEADY_TIME))
        self.get_logger().info(f'{map_name}: bidders {", ".join(self.house.robots)}')

    def now(self):
        return self.get_clock().now().nanoseconds / 1e9

    def publish_result(self, result):
        self.results.publish(String(data=json.dumps(result)))

    def on_request(self, msg):
        target = self.house.resolve(msg.data.strip())
        if target is None:
            self.publish_result({'target': msg.data, 'error': 'unknown destination'})
            return
        if self.api.get_subscription_count() == 0:
            self.publish_result({'target': target, 'error': 'Open-RMF is not ready'})
            return
        now = self.now()
        winner, bids, log = self.house.auction(target, now)
        self.get_logger().info(f'auction for {target}\n{log}')
        if winner is None:
            self.publish_result({'target': target, 'error': 'no robot can reach it'})
            return
        self.house.commit(winner, bids, target, now)
        request_id = f'direct_{uuid.uuid4()}'
        self.pending[request_id] = {
            'target': target, 'winner': winner,
            'bids': {r: round(b[0], 1) for r, b in bids.items()}}
        t_ms = int(now * 1000)
        payload = {
            'type': 'robot_task_request', 'robot': winner, 'fleet': self.house.fleet(winner),
            'request': {
                'unix_millis_request_time': t_ms,
                'unix_millis_earliest_start_time': t_ms,
                'requester': 'auction_house',
                'category': 'compose',
                'fleet_name': self.house.fleet(winner),
                'description': {'category': 'go_to_place', 'phases': [{'activity': {
                    'category': 'go_to_place',
                    'description': {'one_of': [{'waypoint': target}]}}}]}}}
        self.sent[request_id] = time.monotonic()
        self.api.publish(ApiRequest(request_id=request_id, json_msg=json.dumps(payload)))
        self.get_logger().info(f'WINNER {winner} -> {target}')

    def expire(self):
        """Report dispatches that Open-RMF never answered."""
        for request_id in [r for r in self.pending if time.monotonic() - self.sent[r] > 10]:
            result = self.pending.pop(request_id)
            result.update(accepted=False, error='no response from Open-RMF')
            self.get_logger().error(f"no response for {result['target']}")
            self.publish_result(result)

    def on_response(self, msg):
        result = self.pending.pop(msg.request_id, None)
        if result is None:
            return
        result['accepted'] = bool(json.loads(msg.json_msg).get('success'))
        if not result['accepted']:
            self.get_logger().error(f'Open-RMF rejected the task: {msg.json_msg}')
        self.publish_result(result)


def main():
    rclpy.init()
    node = AuctionNode()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, rclpy.executors.ExternalShutdownException):
        pass
