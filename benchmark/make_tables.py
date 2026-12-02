#!/usr/bin/env python3
"""Print the paper's LaTeX tables (mean completion time per setting, secondary metrics)
from results/ and results_clinic/.  python3 make_tables.py > tables.tex"""
import csv
import os

from auction_benchmark import HERE, METHODS, SCENARIOS

NAMES = {'random': 'Random', 'round_robin': 'Round-robin', 'nearest': 'Nearest robot',
         'auction_repo': 'Auction (repo)', 'auction_fixed': 'Auction (fixed)', 'auction_oracle': 'Auction (oracle)'}


def completion_table(rows, n, loads):
    cols = [(p, l) for p in ('hotspot', 'uniform') for l in loads]
    cell = {}
    for m in METHODS:
        for p, l in cols:
            cell[m, p, l] = next(r for r in rows if r['robots'] == str(n) and r['pattern'] == p
                                 and r['load'] == l and r['method'] == m)
    best = {(p, l): min(METHODS, key=lambda m: float(cell[m, p, l]['mean_completion'])) for p, l in cols}
    lines = []
    for m in METHODS:
        out = []
        for p, l in cols:
            r = cell[m, p, l]
            v = f"{float(r['mean_completion']):.1f}"
            if best[p, l] == m:
                v = f"\\textbf{{{v}}}"
            mark = '' if m == 'auction_fixed' else ('$^{*}$' if r['significant'] == '*' else ' ns')
            out.append(f"{v}$\\pm${float(r['ci95']):.1f}{mark}")
        lines.append(f"{NAMES[m]:<18}& " + ' & '.join(out) + r' \\')
    return '\n'.join(lines)


def secondary_rows(path):
    rows = list(csv.DictReader(open(path)))
    out = []
    for r in rows:
        dist = f"{float(r['total_distance']):,.0f}".replace(',', '{,}')
        out.append(f"{NAMES[r['method']]:<18}& {float(r['load_imbalance_cv']):.2f} & {float(r['eta_error']):.1f} & "
                   f"{float(r['close_encounters']):.2f} & {dist} \\\\")
    return '\n'.join(out)


def main():
    for mp, res in (('office', 'results'), ('clinic', 'results_clinic')):
        path = os.path.join(HERE, res)
        if not os.path.exists(os.path.join(path, 'summary_by_setting.csv')):
            continue
        rows = list(csv.DictReader(open(os.path.join(path, 'summary_by_setting.csv'))))
        for n in SCENARIOS[mp]['fleet_sizes']:
            print(f"% {mp}, {n} robots")
            print(completion_table(rows, n, list(SCENARIOS[mp]['loads'])))
        print(f"% {mp}, secondary metrics")
        print(secondary_rows(os.path.join(path, 'secondary_overall.csv')))


if __name__ == '__main__':
    main()
