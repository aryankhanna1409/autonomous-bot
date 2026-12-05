"""ROS-free checks for the auction_house_ros package core."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'auction_house_ros'))

from auction_house_ros.core import AuctionHouse  # noqa: E402


def test_clinic_table_from_the_paper():
    house = AuctionHouse('clinic')
    winner, bids, _ = house.auction('L2_sub_waiting_area_1', 0.0)
    assert winner == 'deliveryRobot_2'
    assert {r: round(b[0], 1) for r, b in bids.items()} == {
        'deliveryRobot_2': 43.4, 'tinyRobot_3': 46.0, 'deliveryRobot_1': 46.1,
        'deliveryRobot_3': 76.3, 'tinyRobot_2': 102.0, 'tinyRobot_1': 103.8}


def test_commit_queues_work_and_resolve_accepts_numbers():
    house = AuctionHouse('office')
    target = house.resolve('HARDWARE_2')
    assert target == 'hardware_2' and house.resolve('1') == 'pantry'
    winner, bids, _ = house.auction(target, 10.0)
    house.commit(winner, bids, target, 10.0)
    assert house.robots[winner]['free_after'] == 10.0 + bids[winner][1] + 5.0
