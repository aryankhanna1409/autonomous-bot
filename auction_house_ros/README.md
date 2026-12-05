# auction_house_ros

The auction house as a ROS 2 (Jazzy) package on top of Open-RMF and Gazebo.
It runs the same `run_auction` as `../auction_house.py` (symlinked, not copied),
using simulation time. Spawning, traffic scheduling and robot-to-robot collision
avoidance are Open-RMF's.

| Executable | Role |
|---|---|
| `auction_node` | `/auction/request` (String) in, auction, direct dispatch to the winner, `/auction/result` (JSON) out |
| `request` | send one destination from the terminal |
| `swarm_view` | wraps `../swarm_view.py` |
| `clear_furniture` | optional Gazebo workaround, below |

## Build

Needs `rmf_demos`, `rmf_demos_maps` and `rmf_demos_gz` with the robot patches in
`../openrmf/` applied (3 robots in the office, 6 in the clinic).

```bash
ln -s /path/to/autonomous-bot/auction_house_ros ~/rmf_ws/src/
cd ~/rmf_ws && colcon build && source install/setup.bash
```

## Run

```bash
ros2 run auction_house_ros clear_furniture        # once, see below
ros2 launch auction_house_ros clinic.launch.xml   # or office.launch.xml; headless:=1, swarm_view:=true
ros2 run auction_house_ros request L2_north_counter
```

Use either this node or the interactive `auction_house.py` in one session. Each
keeps its own record of where robots are and when they will be free, and neither
reads completion events back.

## Furniture workaround

In testing, office robots wedged against drawers beside one lane and a parked
MiR100 beside another, and never arrived. `clear_furniture` copies the furniture
and prop models from `~/.gazebo/models` to `~/.auction_house/models` without
collision geometry; the launch files prefer that folder if it exists. Walls,
doors, lifts and robots are unchanged. Delete the folder to restore stock physics.

## Check a run

```bash
python3 benchmark/e2e_check.py --map office patrol_B pantry coe   # with the sim running
```

One run per map (December 2026, headless, furniture workaround on, 6 requests each):
office with 3 robots 6/6 arrived; clinic with 6 robots 6/6 arrived. This shows the
pipeline works; it is not a performance comparison. Arrival times were often
well above the winning bid (clinic example: bid 43 s, arrived after 153 s).
