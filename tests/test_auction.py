"""Checks that the numbers quoted in the paper come out of the code.

    python3 -m pytest tests/        (or: python3 tests/test_auction.py)
Standard library + pytest only; no ROS needed.
"""
import math
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [ROOT, os.path.join(ROOT, 'benchmark')]

import auction_house as ah  # noqa: E402
import auction_benchmark as ab  # noqa: E402


def fresh(map_name, names=None):
    robots = ah.MAPS[map_name]['robots']
    return {n: dict(robots[n], free_after=0.0) for n in (names or robots)}


def bids_of(map_name, target, robots, t=0.0):
    winner, bids = ah.run_auction(ah.MAPS[map_name], robots, target, t)
    return winner, {r: round(b[0], 1) for r, b in bids.items()}


def test_office_hand_calculation():
    """Paper, Table 'hand calculation': hardware_2 with two free robots."""
    robots = fresh('office', ['tinyRobot1', 'tinyRobot2'])
    winner, bids = ah.run_auction(ah.MAPS['office'], robots, 'hardware_2', 0.0)
    assert winner == 'tinyRobot2'
    assert round(bids['tinyRobot1'][0], 3) == 42.090
    assert round(bids['tinyRobot2'][0], 3) == 8.849


def test_office_busy_robot_loses():
    """Paper, second auction: pantry at t=1 s goes to the farther, free robot."""
    robots = fresh('office', ['tinyRobot1', 'tinyRobot2'])
    world = ah.MAPS['office']
    _, bids = ah.run_auction(world, robots, 'hardware_2', 0.0)
    trip = bids['tinyRobot2'][1]
    robots['tinyRobot2']['pos'] = world['locations']['hardware_2']
    robots['tinyRobot2']['free_after'] = max(0.0, 0.0) + trip + ah.TASK_OVERHEAD
    winner, bids = ah.run_auction(world, robots, 'pantry', 1.0)
    assert winner == 'tinyRobot1'
    assert round(bids['tinyRobot1'][0], 3) == 25.262
    assert round(bids['tinyRobot2'][0], 3) == 30.982


def test_clinic_bids_match_recording():
    """Paper, clinic table: bids printed in the screen recording (all robots free)."""
    winner, bids = bids_of('clinic', 'L2_sub_waiting_area_1', fresh('clinic'))
    assert winner == 'deliveryRobot_2'
    assert bids == {'deliveryRobot_1': 46.1, 'deliveryRobot_2': 43.4, 'deliveryRobot_3': 76.3,
                    'tinyRobot_1': 103.8, 'tinyRobot_2': 102.0, 'tinyRobot_3': 46.0}


def test_clinic_free_tinyrobots_match_screenshot():
    """Paper, Gazebo screenshot: free tinyRobots bid 57.8 / 59.3 / 91.3 s via the lift."""
    _, bids = bids_of('clinic', 'L1_sub_waiting_area_3', fresh('clinic'))
    assert (bids['tinyRobot_1'], bids['tinyRobot_2'], bids['tinyRobot_3']) == (57.8, 59.3, 91.3)


def test_lift_detour_adds_lift_time():
    world = ah.MAPS['clinic']
    start, goal = world['robots']['tinyRobot_3']['pos'], world['locations']['L1_sub_waiting_area_3']
    v = world['fleets']['tinyRobot']['speed']
    expected = min(ah.calculate_distance(start, l) + ah.calculate_distance(l, goal)
                   for l in world['lifts']) / v + ah.LIFT_TIME
    assert math.isclose(ah.travel_time(start, goal, v, world['lifts']), expected)
    assert ah.LIFT_TIME == 20.0


def test_unreachable_robots_sit_out():
    _, bids = bids_of('clinic', 'L1_left_treatment_1', fresh('clinic'))
    assert not any(r.startswith('tinyRobot') for r in bids)


def test_clinic_destination_counts():
    locs = ah.MAPS['clinic']['locations']
    assert len(locs) == 22
    assert sum(1 for v in locs.values() if v[2] == 'L1') == 13
    assert len(ah.MAPS['clinic']['lifts']) == 4


def test_fixed_bookkeeping_matches_dispatcher():
    """The benchmark's fixed auction makes the same choices as auction_house.py
    when fed the same timed task sequence."""
    world = ab.World('clinic', list(ah.MAPS['clinic']['robots']))
    tasks = ab.make_stream(7, 'uniform', 10.0, world.locations, [])
    trace = {}
    ab.run('auction_fixed', tasks, world, 7, trace=trace)
    robots = fresh('clinic')
    for task, outcome in zip(tasks, trace['tasks']):
        winner, bids = ah.run_auction(ah.MAPS['clinic'], robots, task['dest'], task['arrival'])
        assert winner == outcome['robot']
        trip = bids[winner][1]
        robots[winner]['pos'] = ah.MAPS['clinic']['locations'][task['dest']]
        robots[winner]['free_after'] = max(task['arrival'], robots[winner]['free_after']) + trip + ah.TASK_OVERHEAD


def test_wilcoxon_exact():
    # all 5 differences positive: two-sided exact p = 2/32
    assert math.isclose(ab.wilcoxon([2, 3, 4, 5, 6], [1, 1, 1, 1, 1]), 0.0625)
    assert ab.wilcoxon([1, 2], [1, 2]) == 1.0


def test_benchmark_is_deterministic():
    a = ab.run('auction_repo', ab.make_stream(3, 'hotspot', 8.0, ab.World('office', ['tinyRobot1', 'tinyRobot2']).locations,
                                              ab.SCENARIOS['office']['hotspot']),
               ab.World('office', ['tinyRobot1', 'tinyRobot2']), 3)
    b = ab.run('auction_repo', ab.make_stream(3, 'hotspot', 8.0, ab.World('office', ['tinyRobot1', 'tinyRobot2']).locations,
                                              ab.SCENARIOS['office']['hotspot']),
               ab.World('office', ['tinyRobot1', 'tinyRobot2']), 3)
    assert a == b


if __name__ == '__main__':
    import pytest
    sys.exit(pytest.main([__file__, '-q']))
