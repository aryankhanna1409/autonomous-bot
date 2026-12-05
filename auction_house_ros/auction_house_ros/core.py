"""Auction state around auction_house.py. No ROS imports, so it can be tested alone."""
import contextlib
import io

from . import auction_house as ah


class AuctionHouse:

    def __init__(self, map_name, robot_names=None):
        self.world = ah.MAPS[map_name]
        names = robot_names or list(self.world['robots'])
        self.robots = {n: dict(self.world['robots'][n], free_after=0.0) for n in names}

    def resolve(self, text):
        """Accept a destination by name (any case) or by its list number."""
        names = list(self.world['locations'])
        if text.isdigit() and 1 <= int(text) <= len(names):
            return names[int(text) - 1]
        return next((n for n in names if n.lower() == text.lower()), None)

    def auction(self, target, now):
        """Run one auction. Does not change state until commit() is called."""
        log = io.StringIO()
        with contextlib.redirect_stdout(log):
            winner, bids = ah.run_auction(self.world, self.robots, target, now)
        return winner, bids, log.getvalue().rstrip()

    def commit(self, winner, bids, target, now):
        ah.commit_assignment(self.world, self.robots, winner, bids[winner][1], target, now)
        ah.write_auction_file(self.world, target, winner, bids)

    def fleet(self, robot):
        return self.robots[robot]['fleet']
