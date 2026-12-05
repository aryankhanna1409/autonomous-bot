#!/usr/bin/env python3
"""Send requests to a running auction_node and check that the winners arrive.

    python3 benchmark/e2e_check.py --map office --gap 5 pantry coe supplies

A request counts as arrived when the winning robot is seen within --radius metres
of the destination vertex, on the same level. Nothing else counts as success.
"""
import argparse
import glob
import json
import math
import os

import rclpy
import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.qos import QoSProfile
from rmf_fleet_msgs.msg import FleetState
from std_msgs.msg import String


def waypoints(map_name):
    share = get_package_share_directory('rmf_demos_maps')
    out = {}
    for path in glob.glob(os.path.join(share, 'maps', map_name, 'nav_graphs', '*.yaml')):
        with open(path) as f:
            for level, graph in yaml.safe_load(f)['levels'].items():
                for x, y, props in graph['vertices']:
                    if props.get('name'):
                        out[props['name']] = (x, y, level)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('targets', nargs='+')
    ap.add_argument('--map', default='office')
    ap.add_argument('--gap', type=float, default=5.0, help='sim seconds between requests')
    ap.add_argument('--timeout', type=float, default=500.0, help='sim seconds in total')
    ap.add_argument('--radius', type=float, default=0.7)
    args = ap.parse_args()

    places = waypoints(args.map)
    rclpy.init()
    node = rclpy.create_node('e2e_check', parameter_overrides=[
        rclpy.parameter.Parameter('use_sim_time', value=True)])
    robots, jobs = {}, []

    def now():
        return node.get_clock().now().nanoseconds / 1e9

    def on_state(msg):
        for r in msg.robots:
            robots[r.name] = (r.location.x, r.location.y, r.location.level_name)
        for job in jobs:
            pos = robots.get(job.get('winner'))
            goal = places[job['target']]
            if (pos and 'arrived_s' not in job and pos[2] == goal[2]
                    and math.dist(pos[:2], goal[:2]) <= args.radius):
                job['arrived_s'] = round(now() - job['sent'], 1)
                print(f"ARRIVED {job['winner']} at {job['target']} after {job['arrived_s']} s",
                      flush=True)

    def on_result(msg):
        result = json.loads(msg.data)
        for job in jobs:
            if job['target'] == result['target'] and 'result' not in job:
                job.update(result=result, winner=result.get('winner'))
                print('RESULT', msg.data, flush=True)
                break

    node.create_subscription(FleetState, '/fleet_states', on_state, QoSProfile(depth=100))
    node.create_subscription(String, 'auction/result', on_result, 10)
    pub = node.create_publisher(String, 'auction/request', 10)
    while now() == 0 or pub.get_subscription_count() == 0 or not robots:
        rclpy.spin_once(node, timeout_sec=0.2)
    start, queue, next_send = now(), list(args.targets), now() + 5
    while now() - start < args.timeout:
        rclpy.spin_once(node, timeout_sec=0.1)
        if queue and now() >= next_send:
            target = queue.pop(0)
            jobs.append({'target': target, 'sent': now()})
            pub.publish(String(data=target))
            next_send = now() + args.gap
        if not queue and all('arrived_s' in j for j in jobs):
            break
    done = sum('arrived_s' in j for j in jobs)
    print(f'SUMMARY {done}/{len(jobs)} arrived')
    for job in jobs:
        if 'arrived_s' not in job:
            print('NOT ARRIVED', job['target'], job.get('winner'), robots.get(job.get('winner')))
    node.destroy_node()
    rclpy.shutdown()
    raise SystemExit(0 if done == len(jobs) else 1)


if __name__ == '__main__':
    main()
