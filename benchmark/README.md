# Auction benchmark simulator

A standalone re-implementation of the lightweight benchmark described in the paper's Benchmark Design section. It uses only the Python 3 standard library, with no ROS, Gazebo or third-party packages.

```bash
python3 auction_benchmark.py                 # 12 settings x 30 seeds x 6 methods = 2,160 runs (~6 s)
python3 auction_benchmark.py --check-manual  # reproduces the paper's hand-calculated bids
python3 compare_with_paper.py                # writes results/comparison.md (paper vs re-run)
```

## What it models
It copies the following straight from `auction_house.py` (office map): the 10 office locations, the start positions of `tinyRobot1`/`tinyRobot2`/`tinyRobot3`, the speed of 30 units/s, the 5 s docking allowance, and the bid and state update. The six methods are:

- random
- round-robin
- nearest (no penalty)
- auction with the original `time_penalty` bug ("repo"), taken from `Hartixs/Autobot`
- auction with the fix, as in the current repository
- a true-state oracle

The settings are 2 or 3 robots, hotspot or uniform destinations, and one task every 30, 15 or 8 s (Poisson arrivals). Each setting runs 30 streams of 40 tasks, and every method runs on the same stream. Each task's real path is its straight line multiplied by a U(1.0, 1.4) detour factor, which the allocators never see. A close encounter is counted each time two robots come within 60 units while at least one of them is moving, checked every 0.5 s. Significance uses a paired two-sided Wilcoxon signed-rank test against the fixed auction: exact when there are no ties, normal approximation otherwise.

## Choices the paper text leaves open
These are documented here because the original simulator was not available:

1. **Hotspot.** 70% of tasks go to one of `hardware_2`, `lounge`, `patrol_A2` and `pantry`. The other 30% go to **any** of the 10 locations (`--rest all`, the default), so about 82% of tasks land on the hotspot overall. With `--rest rest`, the other 30% go only to the six non-hotspot locations. The default matches the paper's hotspot numbers much more closely. For example, nearest with 3 robots at high load is 139.2 s against the paper's 141.6 s, while `rest` gives 103.0 s.
2. **ETA error.** Every method keeps the straight-line bookkeeping of `auction_house.py`, and the repo variant uses the buggy update. ETA error is the gap between the predicted finish and the real finish. The oracle decides on true state but is scored on the same bookkeeping, which is why its error is not zero.
3. **Motion.** Robots move in a straight line between locations at whatever constant speed covers the detoured path length in the real travel time. This motion is used only for close encounters.

## Output (`results/`)
- `raw_runs.csv`: one row per run (2,160 rows), with mean, p95 completion, mean wait, makespan, total distance, load-imbalance CV, ETA error and close encounters.
- `summary_by_setting.csv`: the mean and 95% CI over seeds, the Wilcoxon p-value against the fixed auction, and the secondary metrics.
- `secondary_overall.csv`: the secondary metrics averaged over all settings.
- `comparison.md`: this re-run against the numbers printed in the paper.

Random seeds differ from the original run, so the numbers are close but not identical. See `comparison.md`.
