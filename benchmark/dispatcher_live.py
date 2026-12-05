#!/usr/bin/env python3
"""Live comparison: Open-RMF's own dispatcher vs. the auction in auction_house.py.

Runs one seeded task stream in a running rmf_demos simulation and records when
each task starts and finishes. Both methods get the same stream:

  rmf      sends a dispatch_task_request, so Open-RMF chooses the robot
  auction  runs auction_house.run_auction and sends a robot_task_request

Launch a FRESH simulation for every run so robots start at the same places.

    ros2 launch rmf_demos_gz office.launch.xml
    python3 benchmark/dispatcher_live.py --map office --method rmf --seed 0
    # restart the simulation, then
    python3 benchmark/dispatcher_live.py --map office --method auction --seed 0

Start and finish are read from the task_id each robot reports on /fleet_states.
All times are simulation seconds.
"""
import argparse
import contextlib
import csv
import io
import json
import os
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.dirname(HERE)]

import auction_benchmark as ab  # noqa: E402
import auction_house as ah  # noqa: E402

FIELDS = ['method', 'map', 'pattern', 'load', 'seed', 'task', 'dest', 'arrival',
          'task_id', 'robot', 'start', 'finish', 'completion', 'status']


class Tracker:
    """Follows tasks through the task_id field of fleet state messages (no ROS)."""

    def __init__(self, rows):
        self.rows = rows
        self.by_id = {}

    def accepted(self, row, task_id):
        row['task_id'] = task_id
        self.by_id[task_id] = row

    def observe(self, robot, task_id, now):
        # The robot's earlier task is over once it reports a different id.
        for row in self.by_id.values():
            if row['robot'] == robot and row['task_id'] != task_id and row['status'] == 'running':
                row.update(finish=now, completion=now - row['arrival'], status='done')
        row = self.by_id.get(task_id)
        if row and row['status'] == 'pending':
            row.update(robot=robot, start=now, status='running')

    def finished(self):
        return all(r['status'] in ('done', 'rejected') for r in self.rows)


def make_payload(method, dest, now_ms, fleet=None, robot=None):
    """Same request that rmf_demos_tasks dispatch_go_to_place builds."""
    request = {
        'unix_millis_request_time': now_ms,
        'unix_millis_earliest_start_time': now_ms,
        'requester': 'dispatcher_live',
        'category': 'compose',
        'description': {'category': 'go_to_place', 'phases': [{'activity': {
            'category': 'go_to_place',
            'description': {'one_of': [{'waypoint': dest}]}}}]},
    }
    if method == 'rmf':
        return {'type': 'dispatch_task_request', 'request': request}
    request['fleet_name'] = fleet
    return {'type': 'robot_task_request', 'robot': robot, 'fleet': fleet, 'request': request}


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument('--map', choices=sorted(ab.SCENARIOS), default='office')
    p.add_argument('--method', choices=['rmf', 'auction'], required=True)
    p.add_argument('--robots', type=int, help='fleet size (default: largest, needs the patch)')
    p.add_argument('--pattern', choices=['uniform', 'hotspot'], default='uniform')
    p.add_argument('--load', choices=['low', 'medium', 'high'], default='medium')
    p.add_argument('--seed', type=int, default=0)
    p.add_argument('--tasks', type=int, default=20)
    p.add_argument('--timeout', type=float, default=3600.0, help='simulation seconds')
    p.add_argument('--out', default=os.path.join(HERE, 'results_live', 'runs.csv'))
    args = p.parse_args()

    import rclpy
    from rclpy.parameter import Parameter
    from rclpy.qos import QoSDurabilityPolicy, QoSProfile, QoSReliabilityPolicy
    from rmf_fleet_msgs.msg import FleetState
    from rmf_task_msgs.msg import ApiRequest, ApiResponse

    scenario = ab.SCENARIOS[args.map]
    size = args.robots or max(scenario['fleet_sizes'])
    names = scenario['fleet_sizes'][size]
    world = ah.MAPS[args.map]
    robots = {n: dict(world['robots'][n], free_after=0.0) for n in names}
    stream = ab.make_stream(args.seed, args.pattern, scenario['loads'][args.load],
                            world['locations'], scenario['hotspot'], n=args.tasks)
    rows = [dict.fromkeys(FIELDS, '') | {
        'method': args.method, 'map': args.map, 'pattern': args.pattern, 'load': args.load,
        'seed': args.seed, 'task': i, 'dest': t['dest'], 'offset': t['arrival'],
        'status': 'waiting'} for i, t in enumerate(stream)]
    tracker = Tracker(rows)
    waiting = {}  # request_id -> row

    rclpy.init()
    node = rclpy.create_node('dispatcher_live')
    node.set_parameters([Parameter('use_sim_time', Parameter.Type.BOOL, True)])
    qos = QoSProfile(depth=100, reliability=QoSReliabilityPolicy.RELIABLE,
                     durability=QoSDurabilityPolicy.TRANSIENT_LOCAL)
    pub = node.create_publisher(ApiRequest, 'task_api_requests', qos)

    def now():
        return node.get_clock().now().nanoseconds / 1e9

    def on_response(msg):
        row = waiting.pop(msg.request_id, None)
        if row is None:
            return
        reply = json.loads(msg.json_msg)
        task_id = reply.get('state', {}).get('booking', {}).get('id')
        if reply.get('success') and task_id:
            tracker.accepted(row, task_id)
        else:
            row['status'] = 'rejected'
            node.get_logger().error(f'task {row["task"]} rejected: {msg.json_msg}')

    def on_fleet(msg):
        for r in msg.robots:
            seen.add(r.name)
            tracker.observe(r.name, r.task_id, now())

    seen = set()  # robots that a fleet adapter has reported

    node.create_subscription(ApiResponse, 'task_api_responses', on_response, qos)
    node.create_subscription(FleetState, '/fleet_states', on_fleet, 100)

    node.get_logger().info('waiting for the simulation clock and the fleets')
    waited = time.monotonic()
    while rclpy.ok() and (now() == 0.0 or pub.get_subscription_count() == 0
                          or not seen.issuperset(names)):
        rclpy.spin_once(node, timeout_sec=0.1)
        if time.monotonic() - waited > 120:
            sys.exit(f'fleets not ready, saw only {sorted(seen)}; restart the simulation')
    settle = now()
    while rclpy.ok() and now() - settle < 10.0:  # let the fleet adapters finish starting
        rclpy.spin_once(node, timeout_sec=0.1)

    begin, sent = now(), 0
    while rclpy.ok() and now() - begin < args.timeout and not tracker.finished():
        rclpy.spin_once(node, timeout_sec=0.05)
        if sent == len(rows) or now() - begin < rows[sent]['offset']:
            continue
        row, t = rows[sent], now()
        fleet = winner = None
        if args.method == 'auction':
            with contextlib.redirect_stdout(io.StringIO()):
                winner, bids = ah.run_auction(world, robots, row['dest'], t)
            if winner is None:
                row['status'] = 'rejected'
                sent += 1
                continue
            fleet = robots[winner]['fleet']
            state = robots[winner]
            state['free_after'] = max(t, state['free_after']) + bids[winner][1] + ah.TASK_OVERHEAD
            state['pos'] = world['locations'][row['dest']]
        request_id = f'{"direct" if winner else "task"}_{uuid.uuid4()}'
        waiting[request_id] = row
        row.update(arrival=t, status='pending')
        msg = ApiRequest()
        msg.request_id = request_id
        msg.json_msg = json.dumps(make_payload(args.method, row['dest'], int(t * 1000),
                                               fleet, winner))
        pub.publish(msg)
        sent += 1

    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    new = not os.path.exists(args.out)
    with open(args.out, 'a', newline='') as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, extrasaction='ignore')
        if new:
            w.writeheader()
        w.writerows(rows)
    done = [r['completion'] for r in rows if r['status'] == 'done']
    print(f'{args.method}: {len(done)}/{len(rows)} tasks finished'
          + (f', mean completion {sum(done) / len(done):.1f} s' if done else ''))
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
