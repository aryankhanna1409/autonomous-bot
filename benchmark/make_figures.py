#!/usr/bin/env python3
"""Regenerate the paper's benchmark charts from summary_by_setting.csv / raw_runs.csv.

    python3 make_figures.py                       # office -> results/fig_*.png
    python3 make_figures.py --map clinic          # clinic -> results_clinic/fig_*.png
Needs matplotlib.
"""
import argparse
import csv
import math
import os
import statistics

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402

from auction_benchmark import HERE, LABELS, METHODS, SCENARIOS  # noqa: E402

COLORS = {'random': '#2b74d6', 'round_robin': '#ec6935', 'nearest': '#1bb07a',
          'auction_repo': '#eda100', 'auction_fixed': '#e77aa4', 'auction_oracle': '#008000'}


def completion_figure(rows, sc, path):
    sizes = list(sc['fleet_sizes'])
    loads = list(sc['loads'])
    fig, axes = plt.subplots(len(sizes), 2, figsize=(13, 4.2 * len(sizes)))
    width = 0.8 / len(METHODS)
    for i, n in enumerate(sizes):
        for j, pat in enumerate(('hotspot', 'uniform')):
            ax = axes[i][j]
            for k, m in enumerate(METHODS):
                ys, es = [], []
                for load in loads:
                    r = next(r for r in rows if r['robots'] == str(n) and r['pattern'] == pat
                             and r['load'] == load and r['method'] == m)
                    ys.append(float(r['mean_completion']))
                    es.append(float(r['ci95']))
                xs = [x + (k - (len(METHODS) - 1) / 2) * width for x in range(len(loads))]
                ax.bar(xs, ys, width * 0.95, yerr=es, capsize=2, color=COLORS[m], label=LABELS[m],
                       error_kw={'elinewidth': 1, 'ecolor': '#444444'})
            names = ['Low load', 'Medium', 'High']
            ax.set_xticks(range(len(loads)))
            ax.set_xticklabels([f"{names[x]}\n(1 task / {sc['loads'][l]:g} s)" if x == 0 else
                                f"{names[x]}\n(1 / {sc['loads'][l]:g} s)" for x, l in enumerate(loads)])
            ax.set_title(f"{n} robots, {pat} destinations", loc='left', fontsize=12)
            ax.set_ylabel('Mean task completion time (s)')
            ax.grid(axis='y', color='#dddddd')
            ax.set_axisbelow(True)
            for side in ('top', 'right'):
                ax.spines[side].set_visible(False)
    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(handles, labels, loc='lower center', ncol=3, frameon=False, fontsize=11)
    fig.suptitle('Task completion time by allocation method (lower is better, bars = 95% CI)',
                 x=0.06, ha='left', fontsize=13)
    fig.tight_layout(rect=(0, 0.07, 1, 0.96))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def eta_figure(raw, path):
    fig, ax = plt.subplots(figsize=(8, 4))
    for k, m in enumerate(METHODS):
        xs = [float(r['eta_error']) for r in raw if r['method'] == m]
        mean = statistics.mean(xs)
        ci = 1.96 * statistics.stdev(xs) / math.sqrt(len(xs))
        y = len(METHODS) - 1 - k
        ax.barh(y, mean, 0.6, color=COLORS[m])
        ax.errorbar(mean, y, xerr=ci, color='#444444', capsize=3)
    ax.set_yticks(range(len(METHODS)))
    ax.set_yticklabels([LABELS[m] for m in reversed(METHODS)])
    ax.set_xlabel('Mean |predicted - actual| finish time (s)')
    ax.set_title("How wrong each method's predicted free time is")
    ax.grid(axis='x', color='#dddddd')
    ax.set_axisbelow(True)
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--map', choices=sorted(SCENARIOS), default='office')
    ap.add_argument('--results', help='results folder (default: results/ or results_<map>/)')
    args = ap.parse_args()
    res = args.results or os.path.join(HERE, 'results' if args.map == 'office' else f'results_{args.map}')
    rows = list(csv.DictReader(open(os.path.join(res, 'summary_by_setting.csv'))))
    raw = list(csv.DictReader(open(os.path.join(res, 'raw_runs.csv'))))
    completion_figure(rows, SCENARIOS[args.map], os.path.join(res, 'fig_completion_time.png'))
    eta_figure(raw, os.path.join(res, 'fig_eta_error.png'))
    print('wrote', os.path.join(res, 'fig_completion_time.png'), 'and fig_eta_error.png')


if __name__ == '__main__':
    main()
