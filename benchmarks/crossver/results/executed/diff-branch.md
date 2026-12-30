# `main` against `branch`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `branch` (`commit:da9813d4dce3`): seqframe 0.3.0, commit `da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7`, wheel `4126787f93556aec`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: no
- Interleaved: yes
- Data `events-1m`: file `6809fa4b55a13679`
- Data `events-10k`: file `e2c8ae1968dfd048`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 4, batch_size 8192
- Candidate layout: target_partitions 4, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| filter_project | comparable | 8.41 ms (8.10 ms to 9.16 ms) | 7.97 ms (7.75 ms to 8.36 ms) | 1.165 / 1.201 | 0.977 | 0.771 to 1.052 | 0.954 | 1.035 | 1.000 |
| window_lag | comparable | 67.16 ms (66.09 ms to 67.84 ms) | 68.53 ms (66.05 ms to 74.39 ms) | 1.133 / 1.052 | 1.057 | 0.965 to 1.101 | 1.051 | 1.016 | 0.996 |
| group_sum | comparable | 15.46 ms (14.84 ms to 18.39 ms) | 16.84 ms (15.00 ms to 18.89 ms) | 1.899 / 1.227 | 0.997 | 0.928 to 1.264 | 1.024 | 0.999 | 1.003 |
| sort_tail | comparable | 122.95 ms (119.90 ms to 128.16 ms) | 118.20 ms (113.99 ms to 123.51 ms) | 2.457 / 1.072 | 0.963 | 0.907 to 1.004 | 0.957 | 0.963 | 0.960 |
| session_count | comparable | 7.34 ms (6.75 ms to 8.59 ms) | 7.63 ms (6.73 ms to 8.87 ms) | 1.259 / 1.349 | 1.076 | 0.886 to 1.384 | 0.993 | n/a | 0.981 |
| pattern_count | comparable | 6.83 ms (6.77 ms to 6.95 ms) | 7.24 ms (7.17 ms to 7.53 ms) | 1.022 / 1.495 | 1.087 | 1.054 to 1.178 | 1.091 | n/a | 0.997 |
| filter_project_10k | comparable | 1.82 ms (1.75 ms to 1.95 ms) | 1.89 ms (1.79 ms to 2.01 ms) | 1.090 / 1.133 | 1.027 | 0.966 to 1.162 | 1.005 | 0.996 | 0.996 |
| window_lag_10k | comparable | 2.29 ms (2.20 ms to 2.37 ms) | 2.48 ms (2.33 ms to 2.74 ms) | 0.848 / 0.982 | 1.086 | 0.955 to 1.221 | 1.087 | 1.082 | 0.997 |
| group_sum_10k | comparable | 2.84 ms (2.67 ms to 2.95 ms) | 2.97 ms (2.80 ms to 3.08 ms) | 0.693 / 0.794 | 1.028 | 0.989 to 1.137 | 1.113 | 1.026 | 1.002 |
| sort_tail_10k | comparable | 3.55 ms (3.45 ms to 3.70 ms) | 3.56 ms (3.37 ms to 3.72 ms) | 0.208 / 0.891 | 1.012 | 0.887 to 1.099 | 1.014 | 1.012 | 0.998 |
| session_count_10k | comparable | 0.74 ms (0.64 ms to 0.78 ms) | 0.72 ms (0.68 ms to 0.75 ms) | 0.639 / 0.801 | 0.997 | 0.920 to 1.153 | 1.002 | n/a | 0.996 |
| pattern_count_10k | comparable | 0.90 ms (0.87 ms to 1.01 ms) | 0.99 ms (0.97 ms to 1.04 ms) | 0.627 / 0.751 | 1.065 | 0.996 to 1.240 | 1.095 | n/a | 0.997 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| filter_project | comparable | 7.89 ms (7.70 ms to 8.27 ms) | 7.73 ms (7.48 ms to 8.19 ms) | 0.953 / 0.896 | 0.973 | 0.930 to 1.055 | 0.991 | 0.975 | 0.992 |
| window_lag | comparable | 68.20 ms (67.65 ms to 69.86 ms) | 68.03 ms (66.63 ms to 72.65 ms) | 1.087 / 2.276 | 0.997 | 0.975 to 1.203 | 1.001 | 1.037 | 1.006 |
| group_sum | comparable | 14.13 ms (13.33 ms to 14.54 ms) | 14.36 ms (14.01 ms to 15.12 ms) | 0.955 / 0.920 | 1.039 | 0.965 to 1.105 | 0.996 | 1.041 | 0.986 |
| sort_tail | comparable | 124.47 ms (116.65 ms to 131.31 ms) | 116.62 ms (113.87 ms to 123.44 ms) | 1.199 / 2.391 | 0.984 | 0.907 to 1.003 | 0.979 | 0.984 | 0.975 |
| session_count | comparable | 6.41 ms (6.03 ms to 6.63 ms) | 5.74 ms (5.26 ms to 6.58 ms) | 1.625 / 1.419 | 0.883 | 0.828 to 1.173 | 0.932 | n/a | 1.017 |
| pattern_count | comparable | 6.75 ms (6.59 ms to 7.06 ms) | 7.28 ms (7.17 ms to 7.47 ms) | 1.521 / 1.247 | 1.076 | 0.816 to 1.079 | 1.095 | n/a | 1.000 |
| filter_project_10k | comparable | 1.82 ms (1.69 ms to 1.87 ms) | 1.87 ms (1.80 ms to 1.99 ms) | 1.015 / 0.890 | 1.036 | 1.017 to 1.162 | 1.013 | 1.061 | 0.997 |
| window_lag_10k | comparable | 2.28 ms (2.23 ms to 2.44 ms) | 2.34 ms (2.31 ms to 2.44 ms) | 0.849 / 1.315 | 1.019 | 0.920 to 1.094 | 1.046 | 1.038 | 0.995 |
| group_sum_10k | comparable | 2.53 ms (2.46 ms to 2.56 ms) | 2.76 ms (2.65 ms to 2.97 ms) | 1.248 / 1.138 | 1.102 | 1.086 to 1.179 | 1.173 | 1.109 | 0.994 |
| sort_tail_10k | comparable | 3.67 ms (3.49 ms to 3.78 ms) | 3.67 ms (3.34 ms to 3.77 ms) | 1.214 / 0.376 | 0.974 | 0.946 to 0.999 | 0.973 | 0.974 | 0.996 |
| session_count_10k | comparable | 0.69 ms (0.63 ms to 0.73 ms) | 0.66 ms (0.61 ms to 0.74 ms) | 0.230 / 0.228 | 0.970 | 0.838 to 1.208 | 0.970 | n/a | 0.996 |
| pattern_count_10k | comparable | 0.99 ms (0.91 ms to 1.02 ms) | 0.98 ms (0.91 ms to 1.10 ms) | 3.311 / 2.489 | 1.038 | 0.854 to 1.462 | 1.052 | n/a | 0.997 |
