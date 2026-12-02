#!/usr/bin/env python3
"""Lightweight benchmark of the auction_house.py allocation rule.

Reproduces the experiment described in the paper's "Benchmark Design" section
and extends it to the multi-floor clinic:
  * 6 allocation methods: random, round-robin, nearest (no penalty),
    auction with the original bookkeeping bug ("repo code"), fixed auction,
    and a true-state "oracle" auction
  * office: 2 or 3 robots; clinic: 4 (stock) or 6 (patched) robots in two fleets
  * hotspot or uniform destinations, low/medium/high load
  * 30 seeds x 40 tasks per setting, every method on the same task stream
  * paired Wilcoxon signed-rank tests against the fixed auction

Map data (locations, robots, fleet speeds, reachability, lifts) and the ETA
function are imported from ../auction_house.py, so the benchmark always uses
exactly what the dispatcher uses. Python 3 standard library only.

    python3 auction_benchmark.py                    # office, writes results/
    python3 auction_benchmark.py --map clinic       # clinic, writes results_clinic/
    python3 auction_benchmark.py --seeds 5          # quick run
    python3 auction_benchmark.py --check-manual     # verify the paper's hand-calculated bids
"""
import argparse
import csv
import math
import os
import random
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for _p in (HERE, os.path.dirname(HERE)):  # auction_house.py next to this file or in the repo root
    if os.path.exists(os.path.join(_p, 'auction_house.py')) and _p not in sys.path:
        sys.path.insert(0, _p)
import auction_house as ah  # noqa: E402

TASK_OVERHEAD = ah.TASK_OVERHEAD  # docking/turning allowance (5 s)
LIFT_TIME = ah.LIFT_TIME          # call, ride and exit a lift (20 s)

# Per-map experiment design. Office values are the ones in the paper.
SCENARIOS = {
    'office': {
        'fleet_sizes': {2: ['tinyRobot1', 'tinyRobot2'],
                        3: ['tinyRobot1', 'tinyRobot2', 'tinyRobot3']},
        'hotspot': ['hardware_2', 'lounge', 'patrol_A2', 'pantry'],  # east side of the office
        'loads': {'low': 30.0, 'medium': 15.0, 'high': 8.0},         # mean seconds between tasks
    },
    'clinic': {
        'fleet_sizes': {4: ['deliveryRobot_1', 'deliveryRobot_2', 'tinyRobot_1', 'tinyRobot_2'],
                        6: ['deliveryRobot_1', 'deliveryRobot_2', 'deliveryRobot_3',
                            'tinyRobot_1', 'tinyRobot_2', 'tinyRobot_3']},
        'hotspot': ['L1_right_nurse_center', 'L1_right_procedure',
                    'L1_right_treatment', 'L1_right_negative_air_pressure'],  # L1 right wing
        'loads': {'low': 40.0, 'medium': 20.0, 'high': 10.0},
    },
}
HOTSPOT_SHARE = 0.70
# Where the other 30% of hotspot-pattern tasks go: 'all' = any location (about 82%
# of tasks then land on the hotspot; this matches the paper's numbers), 'rest' =
# only non-hotspot locations (exactly 70%). Set by --rest.
REST_MODE = 'all'
DETOUR_RANGE = (1.0, 1.4)   # real path = straight line x U(1.0, 1.4); hidden from the allocators
ENCOUNTER_RADIUS = 60.0     # map units, same floor only
ENCOUNTER_DT = 0.5          # seconds, time step for the close-encounter check
TASKS_PER_STREAM = 40

METHODS = ['random', 'round_robin', 'nearest', 'auction_repo', 'auction_fixed', 'auction_oracle']
LABELS = {
    'random': 'Random', 'round_robin': 'Round-robin', 'nearest': 'Nearest (no penalty)',
    'auction_repo': 'Auction (shared-penalty variant)', 'auction_fixed': 'Auction',
    'auction_oracle': 'Auction (true-state oracle)',
}


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


class World:
    """One rmf_demos map as seen by auction_house.py."""

    def __init__(self, name, robot_names):
        m = ah.MAPS[name]
        self.name = name
        self.locations = m['locations']
        self.fleets = m['fleets']
        self.lifts = m['lifts']
        self.robots = {r: m['robots'][r] for r in robot_names}

    def speed(self, robot):
        return self.fleets[self.robots[robot]['fleet']]['speed']

    def can_reach(self, robot, dest):
        reach = self.fleets[self.robots[robot]['fleet']]['reach']
        return reach is None or dest in reach

    def eta(self, robot, start, dest):
        """The dispatcher's estimate: auction_house.travel_time (straight line, lift detour)."""
        return ah.travel_time(start, self.locations[dest], self.speed(robot), self.lifts)

    def real_legs(self, robot, start, dest, detour):
        """Real execution: list of (duration, from_xy, to_xy, level) legs, with a
        ('lift', LIFT_TIME) entry between floors. Path lengths are scaled by the
        hidden detour factor; the lift ride itself is not."""
        goal = self.locations[dest]
        v = self.speed(robot)
        if start[2] == goal[2]:
            return [(dist(start, goal) * detour / v, start, goal, start[2])]
        lift = min(self.lifts, key=lambda l: dist(start, l) + dist(l, goal))
        return [(dist(start, lift) * detour / v, start, lift, start[2]),
                ('lift', LIFT_TIME),
                (dist(lift, goal) * detour / v, lift, goal, goal[2])]


# ---------------------------------------------------------------------------
# Task streams
# ---------------------------------------------------------------------------
def make_stream(seed, pattern, mean_gap, locations, hotspot, n=TASKS_PER_STREAM):
    """Arrival times (Poisson process), destinations and hidden detour factors."""
    rng = random.Random(seed)
    names = list(locations)
    others = names if REST_MODE == 'all' else [k for k in names if k not in hotspot]
    t, tasks = 0.0, []
    for _ in range(n):
        t += rng.expovariate(1.0 / mean_gap)
        if pattern == 'uniform':
            dest = rng.choice(names)
        else:
            dest = rng.choice(hotspot) if rng.random() < HOTSPOT_SHARE else rng.choice(others)
        tasks.append({'arrival': t, 'dest': dest, 'detour': rng.uniform(*DETOUR_RANGE)})
    return tasks


# ---------------------------------------------------------------------------
# One run: allocate each task on arrival, execute it in the "real" world
# ---------------------------------------------------------------------------
def run(method, tasks, world, seed, trace=None):
    """Run one method on one task stream. If `trace` is a dict, it is filled with
    each robot's driven legs and the per-task outcomes (used by plot_routes.py)."""
    rng = random.Random(seed * 7919 + METHODS.index(method))  # only used by 'random'
    names = list(world.robots)
    # What the allocator believes (same bookkeeping as auction_house.py)
    belief = {r: {'pos': world.robots[r]['pos'], 'free_after': 0.0} for r in names}
    # What actually happens (detoured travel)
    real = {r: {'pos': world.robots[r]['pos'], 'free_after': 0.0, 'busy': 0.0, 'dist': 0.0,
                'legs': []} for r in names}
    rr = 0
    out = []

    for task in tasks:
        t, dest, f = task['arrival'], task['dest'], task['detour']
        g = world.locations[dest]
        able = [r for r in names if world.can_reach(r, dest)]  # robots that can't reach sit out

        if method == 'random':
            winner = rng.choice(able)
        elif method == 'round_robin':
            while not world.can_reach(names[rr % len(names)], dest):
                rr += 1
            winner = names[rr % len(names)]
            rr += 1
        elif method == 'nearest':
            winner = min(able, key=lambda r: world.eta(r, belief[r]['pos'], dest))  # ties -> first
        elif method in ('auction_fixed', 'auction_repo'):
            best_bid, winner = math.inf, None
            for r in able:
                time_penalty = max(0.0, belief[r]['free_after'] - t)
                trip = world.eta(r, belief[r]['pos'], dest)
                bid = time_penalty + trip
                if bid < best_bid:
                    best_bid, winner = bid, r
        elif method == 'auction_oracle':
            def true_bid(r):
                legs = world.real_legs(r, real[r]['pos'], dest, f)
                return max(0.0, real[r]['free_after'] - t) + sum(leg[1] if leg[0] == 'lift' else leg[0]
                                                                for leg in legs)
            winner = min(able, key=true_bid)
        else:
            raise ValueError(method)

        # --- allocator's state update (Eq. update) -------------------------
        b = belief[winner]
        if method == 'auction_repo':
            # Original code: travel time recovered with the LAST robot's penalty
            # (the loop variable time_penalty), not the winner's.
            travel = best_bid - time_penalty
        else:
            # Every other method (the oracle included) keeps the straight-line
            # bookkeeping of auction_house.py, so its ETA error is measured on
            # the same basis; the oracle only *decides* on the true state.
            travel = world.eta(winner, b['pos'], dest)
        predicted_finish = max(t, b['free_after']) + travel + TASK_OVERHEAD
        b['free_after'] = predicted_finish
        b['pos'] = g

        # --- real execution --------------------------------------------------
        rs = real[winner]
        start = max(t, rs['free_after'])
        clock = start
        for leg in world.real_legs(winner, rs['pos'], dest, f):
            if leg[0] == 'lift':
                clock += leg[1]
                continue
            dur, a, bxy, level = leg
            rs['legs'].append((clock, clock + dur, a, bxy, level))
            rs['dist'] += dur * world.speed(winner)
            clock += dur
        finish = clock + TASK_OVERHEAD
        rs['busy'] += finish - start
        rs['pos'], rs['free_after'] = g, finish
        out.append({'arrival': t, 'start': start, 'finish': finish,
                    'completion': finish - t, 'wait': start - t,
                    'eta_error': abs(predicted_finish - finish), 'robot': winner})

    if trace is not None:
        trace['legs'] = {r: real[r]['legs'] for r in names}
        trace['tasks'] = out
    completions = [o['completion'] for o in out]
    busy = [real[r]['busy'] for r in names]
    mean_busy = statistics.mean(busy)
    horizon = max(o['finish'] for o in out)
    return {
        'mean_completion': statistics.mean(completions),
        'p95_completion': percentile(completions, 95),
        'mean_wait': statistics.mean(o['wait'] for o in out),
        'makespan': horizon,
        'total_distance': sum(real[r]['dist'] for r in names),
        'load_imbalance_cv': statistics.pstdev(busy) / mean_busy if mean_busy > 0 else 0.0,
        'eta_error': statistics.mean(o['eta_error'] for o in out),
        'close_encounters': close_encounters(real, world, horizon),
    }


def percentile(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def position(legs, start_pos, t):
    """(x, y, level, moving) at time t, or None while riding a lift.
    Straight-line motion at the constant speed that covers each leg in its
    (detoured) travel time."""
    pos = start_pos
    for (t0, t1, a, b, level) in legs:
        if t < t0:
            if pos[2] != level:  # between floors: in the lift
                return None
            return (pos[0], pos[1], pos[2], False)
        if t <= t1:
            s = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return (a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1]), level, True)
        pos = (b[0], b[1], level)
    return (pos[0], pos[1], pos[2], False)


def close_encounters(real, world, horizon):
    """Count onsets of two robots on the same floor within ENCOUNTER_RADIUS while at least one moves."""
    names = list(world.robots)
    starts = {r: world.robots[r]['pos'] for r in names}
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    near = {p: False for p in pairs}
    count, t = 0, 0.0
    while t <= horizon:
        state = {r: position(real[r]['legs'], starts[r], t) for r in names}
        for a, b in pairs:
            sa, sb = state[a], state[b]
            now = (sa is not None and sb is not None and sa[2] == sb[2]
                   and dist(sa, sb) < ENCOUNTER_RADIUS and (sa[3] or sb[3]))
            if now and not near[(a, b)]:
                count += 1
            near[(a, b)] = now
        t += ENCOUNTER_DT
    return count


# ---------------------------------------------------------------------------
# Statistics: two-sided Wilcoxon signed-rank test (exact when possible)
# ---------------------------------------------------------------------------
def wilcoxon(x, y):
    d = [a - b for a, b in zip(x, y) if a != b]
    n = len(d)
    if n == 0:
        return 1.0
    absd = sorted((abs(v), i) for i, v in enumerate(d))
    ranks = [0.0] * n
    i = 0
    ties = False
    while i < n:
        j = i
        while j + 1 < n and absd[j + 1][0] == absd[i][0]:
            j += 1
        if j > i:
            ties = True
        for k in range(i, j + 1):
            ranks[absd[k][1]] = (i + j) / 2.0 + 1
        i = j + 1
    w_plus = sum(r for r, v in zip(ranks, d) if v > 0)
    total = n * (n + 1) / 2
    w = min(w_plus, total - w_plus)
    if not ties and n <= 50:
        # exact null distribution of W+ by dynamic programming
        counts = [0] * (int(total) + 1)
        counts[0] = 1
        for r in range(1, n + 1):
            for s in range(int(total), r - 1, -1):
                counts[s] += counts[s - r]
        p = 2 * sum(counts[:int(w) + 1]) / 2 ** n
        return min(1.0, p)
    mean = total / 2
    var = n * (n + 1) * (2 * n + 1) / 24
    z = (w - mean) / math.sqrt(var)
    return min(1.0, math.erfc(abs(z) / math.sqrt(2)))


def ci95(xs):
    return 1.96 * statistics.stdev(xs) / math.sqrt(len(xs)) if len(xs) > 1 else 0.0


# ---------------------------------------------------------------------------
def check_manual():
    """Reproduce the hand calculation in the paper (Table 2 and the busy-robot case)."""
    w = World('office', ['tinyRobot1', 'tinyRobot2'])
    r1, r2 = w.robots['tinyRobot1']['pos'], w.robots['tinyRobot2']['pos']
    b1, b2 = w.eta('tinyRobot1', r1, 'hardware_2'), w.eta('tinyRobot2', r2, 'hardware_2')
    print(f"hardware_2: R1 bid={b1:.3f}s | R2 bid={b2:.3f}s")
    free2 = b2 + TASK_OVERHEAD
    hw = w.locations['hardware_2']
    print(f"pantry at t=1: R1 bid={w.eta('tinyRobot1', r1, 'pantry'):.3f}s | "
          f"R2 bid={free2 - 1 + w.eta('tinyRobot2', hw, 'pantry'):.3f}s")


def benchmark(map_name, seeds, out_dir, quiet=False):
    sc = SCENARIOS[map_name]
    os.makedirs(out_dir, exist_ok=True)
    metrics = ['mean_completion', 'p95_completion', 'mean_wait', 'makespan', 'total_distance',
               'load_imbalance_cv', 'eta_error', 'close_encounters']
    raw_rows, summary_rows = [], []
    settings = [(n, pat, load) for n in sc['fleet_sizes'] for pat in ('hotspot', 'uniform')
                for load in sc['loads']]
    for si, (n, pat, load) in enumerate(settings):
        world = World(map_name, sc['fleet_sizes'][n])
        res = {m: [] for m in METHODS}
        for seed in range(seeds):
            stream_seed = 1000 * si + seed
            tasks = make_stream(stream_seed, pat, sc['loads'][load], world.locations, sc['hotspot'])
            for m in METHODS:
                r = run(m, tasks, world, stream_seed)
                res[m].append(r)
                raw_rows.append({'robots': n, 'pattern': pat, 'load': load, 'seed': seed, 'method': m,
                                 **{k: round(r[k], 4) for k in metrics}})
        fixed = [r['mean_completion'] for r in res['auction_fixed']]
        for m in METHODS:
            mc = [r['mean_completion'] for r in res[m]]
            p = 1.0 if m == 'auction_fixed' else wilcoxon(mc, fixed)
            row = {'robots': n, 'pattern': pat, 'load': load, 'method': m,
                   'mean_completion': round(statistics.mean(mc), 2), 'ci95': round(ci95(mc), 2),
                   'p_vs_fixed': '' if m == 'auction_fixed' else f"{p:.4g}",
                   'significant': '' if m == 'auction_fixed' else ('*' if p < 0.05 else 'ns')}
            for k in metrics[1:]:
                row[k] = round(statistics.mean(r[k] for r in res[m]), 3)
            summary_rows.append(row)
        if not quiet:
            print(f"done {map_name}: {n} robots, {pat}, {load}")

    with open(os.path.join(out_dir, 'raw_runs.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(raw_rows[0]))
        w.writeheader()
        w.writerows(raw_rows)
    with open(os.path.join(out_dir, 'summary_by_setting.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0]))
        w.writeheader()
        w.writerows(summary_rows)
    # Secondary metrics averaged over all settings (paper's secondary-metrics table)
    with open(os.path.join(out_dir, 'secondary_overall.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['method', 'load_imbalance_cv', 'eta_error', 'close_encounters', 'total_distance'])
        for m in METHODS:
            rows = [r for r in raw_rows if r['method'] == m]
            w.writerow([m] + [round(statistics.mean(r[k] for r in rows), 3)
                              for k in ('load_imbalance_cv', 'eta_error', 'close_encounters', 'total_distance')])
    if not quiet:
        print(f"{len(raw_rows)} runs written to {out_dir}")
    return raw_rows, summary_rows


def main():
    global REST_MODE
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--map', choices=sorted(SCENARIOS), default='office')
    ap.add_argument('--seeds', type=int, default=30)
    ap.add_argument('--out', help='output folder (default: results/ for office, results_clinic/ for clinic)')
    ap.add_argument('--check-manual', action='store_true')
    ap.add_argument('--rest', choices=['rest', 'all'], default='all',
                    help="hotspot pattern: where the non-hotspot 30%% of tasks go (default: %(default)s)")
    args = ap.parse_args()
    REST_MODE = args.rest
    if args.check_manual:
        check_manual()
        return
    out = args.out or os.path.join(HERE, 'results' if args.map == 'office' else f'results_{args.map}')
    benchmark(args.map, args.seeds, out)


if __name__ == '__main__':
    main()
