# This simulator vs. the first draft of the paper

Mean task completion time (s). Each cell: paper / re-run. Significance vs. fixed auction: paper mark / re-run mark (n = ns). `!` marks a cell whose significance verdict changed.


## 2 robots

| Method | hotspot low | hotspot medium | hotspot high | uniform low | uniform medium | uniform high |
|---|---|---|---|---|---|---|
| random | 49.6 / 51.98 (*/*) | 94.9 / 91.99 (*/*) | 167.9 / 164.39 (*/*) | 83.7 / 68.55 (*/*) | 182.7 / 178.45 (*/*) | 287.3 / 271.57 (*/*) |
| round_robin | 39.9 / 39.88 (*/*) | 80.4 / 74.99 (*/*) | 152.1 / 158.14 (*/*) | 59.7 / 53.44 (*/*) | 155.7 / 155.09 (*/*) | 272.0 / 268.14 (*/*) |
| nearest | 28.6 / 28.62 (*/*) | 66.6 / 67.19 (*/*) | 144.5 / 149.69 (*/*) | 28.8 / 28.46 (n/*) ! | 42.9 / 46.13 (*/*) | 94.5 / 96.44 (*/*) |
| auction_repo | 26.4 / 26.45 (n/n) | 49.1 / 47.32 (*/*) | 119.2 / 129.09 (*/*) | 31.3 / 30.72 (*/n) ! | 73.3 / 76.07 (*/n) ! | 188.4 / 202.63 (*/*) |
| auction_fixed | 26.0 / 26.0 | 41.4 / 43.51 | 88.5 / 97.52 | 29.3 / 29.88 | 51.2 / 68.97 | 131.4 / 146.02 |
| auction_oracle | 25.6 / 25.56 (n/n) | 40.1 / 43.53 (*/n) ! | 92.5 / 98.16 (n/n) | 29.3 / 29.59 (n/n) | 54.0 / 73.84 (n/n) | 127.6 / 151.35 (n/n) |

## 3 robots

| Method | hotspot low | hotspot medium | hotspot high | uniform low | uniform medium | uniform high |
|---|---|---|---|---|---|---|
| random | 38.4 / 40.87 (*/*) | 56.5 / 56.06 (*/*) | 98.3 / 91.91 (*/*) | 58.1 / 55.43 (*/*) | 94.4 / 97.19 (*/*) | 160.5 / 152.42 (*/*) |
| round_robin | 33.0 / 31.89 (*/*) | 46.5 / 43.71 (*/*) | 86.0 / 72.86 (*/*) | 44.7 / 43.46 (*/*) | 69.3 / 68.45 (*/*) | 136.3 / 133.97 (*/*) |
| nearest | 27.4 / 26.27 (*/*) | 64.4 / 64.71 (*/*) | 141.6 / 139.16 (*/*) | 20.7 / 20.95 (n/*) ! | 25.6 / 25.96 (n/n) | 47.7 / 45.11 (n/*) ! |
| auction_repo | 18.4 / 18.47 (*/*) | 23.1 / 21.17 (n/n) | 36.3 / 36.95 (*/*) | 20.7 / 20.56 (n/*) ! | 25.6 / 27.12 (n/*) ! | 49.6 / 52.01 (*/*) |
| auction_fixed | 19.6 / 19.7 | 22.3 / 20.61 | 30.5 / 28.55 | 20.4 / 20.13 | 24.3 / 25.25 | 41.5 / 36.98 |
| auction_oracle | 19.2 / 19.69 (n/n) | 21.8 / 20.51 (n/n) | 32.7 / 28.31 (n/n) | 20.2 / 20.22 (n/n) | 24.6 / 25.13 (n/n) | 42.1 / 39.65 (n/n) |

## Secondary metrics (all settings)

| Method | CV paper/re-run | ETA error (s) | Close encounters | Total distance |
|---|---|---|---|---|
| random | 0.19 / 0.19 | 27.5 / 26.96 | 8.25 / 8.79 | 35662 / 34482.15 |
| round_robin | 0.13 / 0.12 | 24.6 / 24.64 | 7.83 / 8.22 | 35631 / 34431.78 |
| nearest | 0.59 / 0.59 | 14.0 / 14.33 | 0.02 / 0.01 | 16625 / 16322.41 |
| auction_repo | 0.24 / 0.25 | 36.2 / 38.27 | 1.65 / 1.72 | 19575 / 19521.93 |
| auction_fixed | 0.23 / 0.22 | 10.0 / 10.99 | 0.66 / 0.75 | 18474 / 18566.17 |
| auction_oracle | 0.21 / 0.21 | 9.8 / 10.93 | 0.91 / 1.01 | 18670 / 19021.83 |

## Bug cost at high load (repo vs fixed)

| Setting | Paper | Re-run |
|---|---|---|
| 2 robots, hotspot | +35% | +32% |
| 2 robots, uniform | +43% | +39% |
| 3 robots, hotspot | +19% | +29% |
| 3 robots, uniform | +20% | +41% |
