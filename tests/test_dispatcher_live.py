"""ROS-free checks for benchmark/dispatcher_live.py."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'benchmark')]

import dispatcher_live as dl  # noqa: E402


def row(arrival):
    return {'arrival': arrival, 'robot': '', 'task_id': '', 'status': 'pending'}


def test_tracker_follows_queued_tasks():
    a, b = row(0.0), row(1.0)
    t = dl.Tracker([a, b])
    t.accepted(a, 'a')
    t.accepted(b, 'b')
    t.observe('r1', 'a', 2.0)
    t.observe('r2', '', 3.0)
    assert a['status'] == 'running' and b['status'] == 'pending'
    t.observe('r1', 'b', 10.0)
    assert a['completion'] == 10.0 and b['status'] == 'running'
    t.observe('r1', '', 15.0)
    assert b['completion'] == 14.0 and t.finished()


def test_only_the_auction_names_a_robot():
    rmf = dl.make_payload('rmf', 'pantry', 0)
    ours = dl.make_payload('auction', 'pantry', 0, 'tinyRobot', 'tinyRobot1')
    assert rmf['type'] == 'dispatch_task_request' and 'robot' not in rmf
    assert ours['type'] == 'robot_task_request' and ours['robot'] == 'tinyRobot1'
