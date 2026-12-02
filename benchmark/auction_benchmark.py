#!/usr/bin/env python3
"""Lightweight benchmark of the auction_house.py allocation rule (Open-RMF office world).

Reproduces the experiment described in the paper's "Benchmark Design" section:
  * 6 allocation methods: random, round-robin, nearest (no penalty),
    auction with the original bookkeeping bug ("repo code"), fixed auction,
    and a true-state "oracle" auction
  * 2 or 3 robots, hotspot or uniform destinations, low/medium/high load
  * 30 seeds x 40 tasks per setting, every method on the same task stream
  * paired Wilcoxon signed-rank tests against the fixed auction

Pure Python 3 standard library; no ROS, Gazebo or third-party packages needed.

    python3 auction_benchmark.py                 # full run, writes results/ next to this file
    python3 auction_benchmark.py --seeds 5       # quick run
    python3 auction_benchmark.py --check-manual  # verify the paper's hand-calculated bids
"""
import argparse
import csv
import math
import os
import random
import statistics

# ---------------------------------------------------------------------------
# World: identical to MAPS["office"] in auction_house.py (building.yaml pixels)
# ---------------------------------------------------------------------------
LOCATIONS = {
    'pantry': (1990.00, 638.36),
    'lounge': (2438.39, 471.24),
    'supplies': (770.88, 383.43),
    'hardware_2': (2474.55, 885.64),
    'coe': (631.56, 587.89),
    'patrol_A1': (1191.44, 824.46),
    'patrol_A2': (2238.47, 477.12),
    'patrol_B': (943.63, 1273.43),
    'patrol_D1': (1991.12, 812.87),
    'patrol_D2': (1210.54, 365.25),
}
ROBOT_STARTS = {
    'tinyRobot1': (1232.42, 658.57),
    'tinyRobot2': (2412.58, 627.50),
    'tinyRobot3': (1365.11, 1120.36),  # tinyRobot3_charger, rmf_demos_tinyRobot3.patch
}
SPEED = 30.0          # map units per second, as in auction_house.py
TASK_OVERHEAD = 5.0   # docking/turning allowance, as in auction_house.py

HOTSPOT = ['hardware_2', 'lounge', 'patrol_A2', 'pantry']  # east side of the office
HOTSPOT_SHARE = 0.70
# Where the other 30% go: 'rest' = the six non-hotspot locations (exactly 70% hotspot),
# 'all' = any of the ten locations (about 82% hotspot overall). Set by --rest.
REST_MODE = 'all'
LOADS = {'low': 30.0, 'medium': 15.0, 'high': 8.0}  # mean seconds between task arrivals
DETOUR_RANGE = (1.0, 1.4)   # real path = straight line x U(1.0, 1.4); hidden from the auction
ENCOUNTER_RADIUS = 60.0     # map units
ENCOUNTER_DT = 0.5          # seconds, time step for the close-encounter check
TASKS_PER_STREAM = 40

METHODS = ['random', 'round_robin', 'nearest', 'auction_repo', 'auction_fixed', 'auction_oracle']
LABELS = {
    'random': 'Random', 'round_robin': 'Round-robin', 'nearest': 'Nearest robot',
    'auction_repo': 'Auction (repo)', 'auction_fixed': 'Auction (fixed)',
    'auction_oracle': 'Auction (oracle)',
}


def dist(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


# ---------------------------------------------------------------------------
# Task streams
# ---------------------------------------------------------------------------
def OTHERS_POOL(others):
    return others if REST_MODE == 'rest' else list(LOCATIONS)


def make_stream(seed, pattern, mean_gap, n=TASKS_PER_STREAM):
    """Arrival times (Poisson process), destinations and hidden detour factors."""
    rng = random.Random(seed)
    others = [k for k in LOCATIONS if k not in HOTSPOT]
    t, tasks = 0.0, []
    for _ in range(n):
        t += rng.expovariate(1.0 / mean_gap)
        if pattern == 'uniform':
            dest = rng.choice(list(LOCATIONS))
        else:
            dest = rng.choice(HOTSPOT) if rng.random() < HOTSPOT_SHARE else rng.choice(OTHERS_POOL(others))
        tasks.append({'arrival': t, 'dest': dest, 'detour': rng.uniform(*DETOUR_RANGE)})
    return tasks


# ---------------------------------------------------------------------------
# One run: allocate each task on arrival, execute it in the "real" world
# ---------------------------------------------------------------------------
def run(method, tasks, robots, seed):
    rng = random.Random(seed * 7919 + METHODS.index(method))  # only used by 'random'
    names = list(robots)
    # What the allocator believes (same bookkeeping as auction_house.py)
    belief = {r: {'pos': robots[r], 'free_after': 0.0} for r in names}
    # What actually happens (detoured travel)
    real = {r: {'pos': robots[r], 'free_after': 0.0, 'busy': 0.0, 'dist': 0.0, 'segs': []} for r in names}
    rr = 0
    out = []

    for task in tasks:
        t, g, f = task['arrival'], LOCATIONS[task['dest']], task['detour']

        if method == 'random':
            winner = rng.choice(names)
        elif method == 'round_robin':
            winner = names[rr % len(names)]
            rr += 1
        elif method == 'nearest':
            winner = min(names, key=lambda r: dist(belief[r]['pos'], g))  # ties -> listed first
        elif method in ('auction_fixed', 'auction_repo'):
            best_bid, winner = math.inf, None
            for r in names:
                time_penalty = max(0.0, belief[r]['free_after'] - t)
                trip = dist(belief[r]['pos'], g) / SPEED
                bid = time_penalty + trip
                if bid < best_bid:
                    best_bid, winner = bid, r
        elif method == 'auction_oracle':
            def true_bid(r):
                return max(0.0, real[r]['free_after'] - t) + dist(real[r]['pos'], g) * f / SPEED
            winner = min(names, key=true_bid)
        else:
            raise ValueError(method)

        # --- allocator's state update (Eq. update) -------------------------
        b = belief[winner]
        trip_w = dist(b['pos'], g) / SPEED
        if method == 'auction_repo':
            # Original code: travel time recovered with the LAST robot's penalty
            # (the loop variable time_penalty), not the winner's.
            travel = best_bid - time_penalty
        else:
            # Every other method (the oracle included) keeps the straight-line
            # bookkeeping of auction_house.py, so its ETA error is measured on
            # the same basis; the oracle only *decides* on the true state.
            travel = trip_w
        predicted_finish = max(t, b['free_after']) + travel + TASK_OVERHEAD
        b['free_after'] = predicted_finish
        b['pos'] = g

        # --- real execution --------------------------------------------------
        rs = real[winner]
        start = max(t, rs['free_after'])
        path = dist(rs['pos'], g) * f
        travel_real = path / SPEED
        finish = start + travel_real + TASK_OVERHEAD
        rs['segs'].append((start, start + travel_real, rs['pos'], g))
        rs['busy'] += travel_real + TASK_OVERHEAD
        rs['dist'] += path
        rs['pos'], rs['free_after'] = g, finish
        out.append({'arrival': t, 'start': start, 'finish': finish,
                    'completion': finish - t, 'wait': start - t,
                    'eta_error': abs(predicted_finish - finish), 'robot': winner})

    completions = [o['completion'] for o in out]
    busy = [real[r]['busy'] for r in names]
    mean_busy = statistics.mean(busy)
    return {
        'mean_completion': statistics.mean(completions),
        'p95_completion': percentile(completions, 95),
        'mean_wait': statistics.mean(o['wait'] for o in out),
        'makespan': max(o['finish'] for o in out),
        'total_distance': sum(real[r]['dist'] for r in names),
        'load_imbalance_cv': statistics.pstdev(busy) / mean_busy if mean_busy > 0 else 0.0,
        'eta_error': statistics.mean(o['eta_error'] for o in out),
        'close_encounters': close_encounters(real, names, max(o['finish'] for o in out)),
    }


def percentile(xs, p):
    xs = sorted(xs)
    k = (len(xs) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def position(segs, start_pos, t):
    """Robot position at time t and whether it is driving. Straight-line motion
    at the constant speed that covers the segment in its (detoured) travel time."""
    pos = start_pos
    for (t0, t1, a, b) in segs:
        if t < t0:
            return pos, False
        if t <= t1:
            s = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
            return (a[0] + s * (b[0] - a[0]), a[1] + s * (b[1] - a[1])), True
        pos = b
    return pos, False


def close_encounters(real, names, horizon):
    """Count onsets of two robots being within ENCOUNTER_RADIUS while at least one moves."""
    starts = {r: (real[r]['segs'][0][2] if real[r]['segs'] else real[r]['pos']) for r in names}
    pairs = [(a, b) for i, a in enumerate(names) for b in names[i + 1:]]
    near = {p: False for p in pairs}
    count, t = 0, 0.0
    while t <= horizon:
        state = {r: position(real[r]['segs'], starts[r], t) for r in names}
        for a, b in pairs:
            (pa, ma), (pb, mb) = state[a], state[b]
            now = dist(pa, pb) < ENCOUNTER_RADIUS and (ma or mb)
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
    r1, r2 = ROBOT_STARTS['tinyRobot1'], ROBOT_STARTS['tinyRobot2']
    g = LOCATIONS['hardware_2']
    b1, b2 = dist(r1, g) / SPEED, dist(r2, g) / SPEED
    print(f"hardware_2: R1 d={dist(r1, g):.3f} bid={b1:.3f}s | R2 d={dist(r2, g):.3f} bid={b2:.3f}s")
    free2 = b2 + TASK_OVERHEAD
    p = LOCATIONS['pantry']
    print(f"pantry at t=1: R1 bid={dist(r1, p) / SPEED:.3f}s | "
          f"R2 bid={free2 - 1:.3f} + {dist(g, p) / SPEED:.3f} = {free2 - 1 + dist(g, p) / SPEED:.3f}s")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--seeds', type=int, default=30)
    ap.add_argument('--out', default=os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results'))
    ap.add_argument('--check-manual', action='store_true')
    ap.add_argument('--rest', choices=['rest', 'all'], default='all',
                    help="hotspot pattern: where the non-hotspot 30%% of tasks go (default: %(default)s)")
    args = ap.parse_args()
    global REST_MODE
    REST_MODE = args.rest
    if args.check_manual:
        check_manual()
        return

    os.makedirs(args.out, exist_ok=True)
    metrics = ['mean_completion', 'p95_completion', 'mean_wait', 'makespan', 'total_distance',
               'load_imbalance_cv', 'eta_error', 'close_encounters']
    raw_rows, summary_rows = [], []
    settings = [(n, pat, load) for n in (2, 3) for pat in ('hotspot', 'uniform') for load in LOADS]
    for si, (n, pat, load) in enumerate(settings):
        robots = {k: ROBOT_STARTS[k] for k in list(ROBOT_STARTS)[:n]}
        res = {m: [] for m in METHODS}
        for seed in range(args.seeds):
            stream_seed = 1000 * si + seed
            tasks = make_stream(stream_seed, pat, LOADS[load])
            for m in METHODS:
                r = run(m, tasks, robots, stream_seed)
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
        print(f"done {n} robots, {pat}, {load}")

    with open(os.path.join(args.out, 'raw_runs.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(raw_rows[0]))
        w.writeheader()
        w.writerows(raw_rows)
    with open(os.path.join(args.out, 'summary_by_setting.csv'), 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(summary_rows[0]))
        w.writeheader()
        w.writerows(summary_rows)

    # Secondary metrics averaged over all settings (paper's secondary-metrics table)
    with open(os.path.join(args.out, 'secondary_overall.csv'), 'w', newline='') as f:
        w = csv.writer(f)
        w.writerow(['method', 'load_imbalance_cv', 'eta_error', 'close_encounters', 'total_distance'])
        for m in METHODS:
            rows = [r for r in raw_rows if r['method'] == m]
            w.writerow([m] + [round(statistics.mean(r[k] for r in rows), 3)
                              for k in ('load_imbalance_cv', 'eta_error', 'close_encounters', 'total_distance')])
    print(f"{len(raw_rows)} runs written to {args.out}")


if __name__ == '__main__':
    main()
