#!/usr/bin/env python3
"""Compare results/summary_by_setting.csv with the numbers in the paper's first draft, which
came from an earlier, unpublished version of this simulator. Writes results/comparison.md."""
import csv, os
HERE = os.path.dirname(os.path.abspath(__file__))
M = ['random', 'round_robin', 'nearest', 'auction_repo', 'auction_fixed', 'auction_oracle']
COLS = [(p, l) for p in ('hotspot', 'uniform') for l in ('low', 'medium', 'high')]
# Paper values: mean completion time (s), order = hotspot L/M/H, uniform L/M/H
PAPER = {
 '2': {'random': [49.6, 94.9, 167.9, 83.7, 182.7, 287.3], 'round_robin': [39.9, 80.4, 152.1, 59.7, 155.7, 272.0],
       'nearest': [28.6, 66.6, 144.5, 28.8, 42.9, 94.5], 'auction_repo': [26.4, 49.1, 119.2, 31.3, 73.3, 188.4],
       'auction_fixed': [26.0, 41.4, 88.5, 29.3, 51.2, 131.4], 'auction_oracle': [25.6, 40.1, 92.5, 29.3, 54.0, 127.6]},
 '3': {'random': [38.4, 56.5, 98.3, 58.1, 94.4, 160.5], 'round_robin': [33.0, 46.5, 86.0, 44.7, 69.3, 136.3],
       'nearest': [27.4, 64.4, 141.6, 20.7, 25.6, 47.7], 'auction_repo': [18.4, 23.1, 36.3, 20.7, 25.6, 49.6],
       'auction_fixed': [19.6, 22.3, 30.5, 20.4, 24.3, 41.5], 'auction_oracle': [19.2, 21.8, 32.7, 20.2, 24.6, 42.1]},
}
PAPER_SIG = {  # paper's significance marks vs fixed ('*' or 'ns')
 '2': {'random': '******', 'round_robin': '******', 'nearest': '***n**', 'auction_repo': 'n*****', 'auction_oracle': 'n*nnnn'},
 '3': {'random': '******', 'round_robin': '******', 'nearest': '***nnn', 'auction_repo': '*n*nn*', 'auction_oracle': 'nnnnnn'},
}
PAPER_SEC = {'random': (0.19, 27.5, 8.25, 35662), 'round_robin': (0.13, 24.6, 7.83, 35631), 'nearest': (0.59, 14.0, 0.02, 16625),
             'auction_repo': (0.24, 36.2, 1.65, 19575), 'auction_fixed': (0.23, 10.0, 0.66, 18474), 'auction_oracle': (0.21, 9.8, 0.91, 18670)}
rows = list(csv.DictReader(open(os.path.join(HERE, 'results', 'summary_by_setting.csv'))))
get = lambda n, p, l, m: next(r for r in rows if r['robots'] == n and r['pattern'] == p and r['load'] == l and r['method'] == m)
out = ['# This simulator vs. the first draft of the paper\n', 'Mean task completion time (s). Each cell: paper / re-run. Significance vs. fixed auction: paper mark / re-run mark (n = ns). `!` marks a cell whose significance verdict changed.\n']
for n in ('2', '3'):
    out.append(f'\n## {n} robots\n\n| Method | ' + ' | '.join(f'{p} {l}' for p, l in COLS) + ' |\n|---|' + '---|' * 6)
    for m in M:
        cells = []
        for i, (p, l) in enumerate(COLS):
            r = get(n, p, l, m)
            if m == 'auction_fixed':
                cells.append(f"{PAPER[n][m][i]} / {r['mean_completion']}")
            else:
                ps, rs = PAPER_SIG[n][m][i], ('*' if r['significant'] == '*' else 'n')
                cells.append(f"{PAPER[n][m][i]} / {r['mean_completion']} ({ps}/{rs}){' !' if ps != rs else ''}")
        out.append(f'| {m} | ' + ' | '.join(cells) + ' |')
sec = {r[0]: r[1:] for r in list(csv.reader(open(os.path.join(HERE, 'results', 'secondary_overall.csv'))))[1:]}
out.append('\n## Secondary metrics (all settings)\n\n| Method | CV paper/re-run | ETA error (s) | Close encounters | Total distance |\n|---|---|---|---|---|')
for m in M:
    out.append(f'| {m} | ' + ' | '.join(f'{a} / {float(b):.2f}' for a, b in zip(PAPER_SEC[m], sec[m])) + ' |')
out.append('\n## Bug cost at high load (repo vs fixed)\n\n| Setting | Paper | Re-run |\n|---|---|---|')
for n in ('2', '3'):
    for i, p in ((2, 'hotspot'), (5, 'uniform')):
        pr = PAPER[n]['auction_repo'][i] / PAPER[n]['auction_fixed'][i] - 1
        rr = float(get(n, p, 'high', 'auction_repo')['mean_completion']) / float(get(n, p, 'high', 'auction_fixed')['mean_completion']) - 1
        out.append(f'| {n} robots, {p} | +{pr:.0%} | +{rr:.0%} |')
open(os.path.join(HERE, 'results', 'comparison.md'), 'w').write('\n'.join(out) + '\n')
print('\n'.join(out))
