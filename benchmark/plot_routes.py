#!/usr/bin/env python3
"""Draw the routes each robot drove in one benchmark run, on the real rmf_demos map.

Compares two allocation methods on the same task stream, one row per method and
one column per floor, using swarm_view.py's map drawing (walls, doors, lanes, lifts).

    python3 plot_routes.py --map clinic --building path/to/clinic.building.yaml \
        --robots 6 --pattern hotspot --load high --seed 0 --out routes_clinic.png
Needs matplotlib and PyYAML.
"""
import argparse
import os
import sys

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

import auction_benchmark as ab  # noqa: E402

sys.path.insert(0, os.path.dirname(ab.HERE))
import swarm_view as sv  # noqa: E402

ROBOT_COLORS = ['#d9480f', '#f08c00', '#2b8a3e', '#1971c2', '#7048e8', '#0c8599']


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--map', choices=sorted(ab.SCENARIOS), default='clinic')
    ap.add_argument('--building', required=True, help='path to <map>.building.yaml (patched rmf_demos_maps)')
    ap.add_argument('--robots', type=int)
    ap.add_argument('--pattern', choices=['hotspot', 'uniform'], default='hotspot')
    ap.add_argument('--load', default='high')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--methods', nargs=2, default=['nearest', 'auction_fixed'])
    ap.add_argument('--out', required=True)
    args = ap.parse_args()

    sc = ab.SCENARIOS[args.map]
    n = args.robots or max(sc['fleet_sizes'])
    world = ab.World(args.map, sc['fleet_sizes'][n])
    # same stream seed as the benchmark uses for this setting
    settings = [(k, p, l) for k in sc['fleet_sizes'] for p in ('hotspot', 'uniform') for l in sc['loads']]
    si = settings.index((n, args.pattern, args.load))
    tasks = ab.make_stream(1000 * si + args.seed, args.pattern, sc['loads'][args.load],
                           world.locations, sc['hotspot'])

    levels, lifts = sv.load_building(args.building)
    floors = list(levels)
    pad = 90
    bounds = {}
    for fl, lv in levels.items():
        # Bound by what is drawn (walls, lanes, floor outline), not every vertex:
        # stray reference vertices far from the building would shrink the map.
        d = lv['data']
        used = {i for key in ('walls', 'lanes', 'doors') for e in d.get(key, []) for i in e[:2]}
        used |= {i for f in d.get('floors', []) for i in f['vertices']}
        V = d['vertices']
        xs = [V[i][0] for i in used] or [v[0] for v in V]
        ys = [V[i][1] for i in used] or [v[1] for v in V]
        bounds[fl] = (min(xs) - pad, max(xs) + pad, max(ys) + pad, min(ys) - pad)
    # Size the figure to the maps' shape so the floor plans fill their panels
    aspect = max((b[2] - b[3]) / (b[1] - b[0]) for b in bounds.values())
    fig, axes = plt.subplots(2, len(floors), figsize=(5.4 * len(floors), 2 * (5.4 * aspect + 1.3)),
                             squeeze=False)
    colors = {r: ROBOT_COLORS[i % len(ROBOT_COLORS)] for i, r in enumerate(world.robots)}
    summaries = []
    for row, method in enumerate(args.methods):
        trace = {}
        res = ab.run(method, tasks, world, 1000 * si + args.seed, trace=trace)
        counts = {r: sum(1 for t in trace['tasks'] if t['robot'] == r) for r in world.robots}
        for col, floor in enumerate(floors):
            ax = axes[row][col]
            sv.draw_level(ax, floor, levels[floor], lifts)
            for r, legs in trace['legs'].items():
                for (_, _, a, b, level) in legs:
                    if level == floor:
                        ax.annotate('', xy=b[:2], xytext=a[:2], zorder=5,
                                    arrowprops=dict(arrowstyle='-|>', color=colors[r], lw=1.6, alpha=0.6))
                start = world.robots[r]['pos']
                if start[2] == floor:
                    ax.scatter([start[0]], [start[1]], s=140, color=colors[r], edgecolors='white',
                               linewidths=1.5, zorder=6)
            for d in set(t['dest'] for t in tasks):
                x, y, level = world.locations[d]
                if level == floor and d in sc['hotspot']:
                    ax.scatter([x], [y], marker='*', s=260, color='#fab005', edgecolors='#212529', zorder=7)
            ax.set_xlim(*bounds[floor][:2])
            ax.set_ylim(*bounds[floor][2:])
            ax.set_title(f"{ab.LABELS[method]}: {floor}" if len(floors) > 1 else ab.LABELS[method],
                         fontsize=12, fontweight='bold')
        summary = '   '.join(f"{r}: {c}" for r, c in counts.items())
        # Figure-level text so it does not take part in the axes layout
        summaries.append((row, f"Tasks per robot  {summary}\nMean completion {res['mean_completion']:.1f} s,"
                               f" close encounters {res['close_encounters']}"))
    handles = [plt.Line2D([], [], color=c, lw=3, label=r) for r, c in colors.items()]
    handles.append(plt.Line2D([], [], marker='*', color='#fab005', markeredgecolor='#212529', lw=0,
                              markersize=12, label='hotspot destination'))
    fig.legend(handles=handles, loc='lower center', ncol=len(handles), frameon=False, fontsize=9)
    fig.subplots_adjust(left=0.01, right=0.99, top=0.96, bottom=0.08, wspace=0.03, hspace=0.22)
    for row, text in summaries:
        fig.text(0.02, axes[row][0].get_position().y0 - 0.01, text, fontsize=9, va='top', family='monospace')
    fig.savefig(args.out, dpi=150)
    print('wrote', args.out)


if __name__ == '__main__':
    main()
