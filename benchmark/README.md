# Auction benchmark simulator

A lightweight benchmark of the allocation rule in `../auction_house.py`, used for the paper's results. Map data (locations, robots, fleet speeds, reachability, lifts) and the ETA function are **imported from `auction_house.py`**, so the benchmark always uses exactly what the dispatcher uses. The simulator itself needs only the Python 3 standard library.

```bash
python3 auction_benchmark.py                  # office: 2/3 robots,   2,160 runs (~6 s)  -> results/
python3 auction_benchmark.py --map clinic     # clinic: 4/6 robots,   2,160 runs (~20 s) -> results_clinic/
python3 auction_benchmark.py --check-manual   # the paper's hand-calculated bids
python3 make_figures.py [--map clinic]        # completion-time and ETA-error charts (matplotlib)
python3 plot_routes.py --map clinic --building <clinic.building.yaml> --out routes.png   # one run drawn on the map
python3 compare_with_paper.py                 # this simulator vs. the paper's first-draft numbers
python3 -m pytest ../tests                    # checks the paper's quoted numbers against the code
```

## Experiment
| | Office | Clinic |
|---|---|---|
| Robots | 2 (`tinyRobot1/2`) or 3 (+`tinyRobot3`, office patch) | 4 (stock: `deliveryRobot_1/2`, `tinyRobot_1/2`) or 6 (+`deliveryRobot_3`, `tinyRobot_3`, clinic patch) |
| Load (mean s between tasks) | 30 / 15 / 8 | 40 / 20 / 10 |
| Hotspot | `hardware_2`, `lounge`, `patrol_A2`, `pantry` | the four `L1_right_*` rooms |

Both maps use the same rules:
- Tasks arrive as a Poisson process, with 30 streams (seeds) of 40 tasks per setting. All six methods run on the same stream.
- **Hotspot destinations:** 70% of tasks go to one of the 4 hotspot locations and 30% go to any location, so about 82% of tasks land on the hotspot overall (`--rest rest` gives exactly 70%).
- **Hidden detour:** each task's real path is its straight-line length times U(1.0, 1.4). Lift rides take exactly `LIFT_TIME`. The allocators never see the detour factor.
- **Methods:** random, round-robin, nearest (the auction without the waiting penalty), the original auction with the `time_penalty` bug (Hartixs/Autobot), the fixed auction (this repository), and a true-state oracle. Robots whose fleet cannot reach a destination are excluded from every method.
- **Metrics:** mean, p95 completion, wait, makespan, distance, load-imbalance CV of busy time, ETA error (|predicted − real finish|, using each method's straight-line bookkeeping), and close encounters (two robots on the same floor within 60 map units while one is moving, checked every 0.5 s).
- **Statistics:** mean ± 1.96 SE over the seeds, and a paired two-sided Wilcoxon signed-rank test against the fixed auction (exact when there are no ties).

## Output (`results/`, `results_clinic/`)
- `raw_runs.csv`: one row per run.
- `summary_by_setting.csv`: mean, CI, the Wilcoxon p-value against the fixed auction, and the secondary metrics.
- `secondary_overall.csv`: the secondary metrics averaged over all settings.
- `fig_completion_time.png` and `fig_eta_error.png`: the charts.
- `comparison.md` (office only): this simulator against the first-draft numbers.

## Live baseline: Open-RMF's dispatcher
`dispatcher_live.py` sends the same seeded task stream either to Open-RMF's dispatcher (`--method rmf`) or through the auction (`--method auction`) in a running `rmf_demos` simulation. It needs ROS 2 and Open-RMF; restart the simulation before every run. Results are appended to `results_live/runs.csv`. Usage is in the script's docstring.
