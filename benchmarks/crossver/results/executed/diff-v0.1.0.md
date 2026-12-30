# `main` against `v0.1.0`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `v0.1.0` (`tag:v0.1.0`): ltseq 0.1.0, commit `7c268b64e9f0307d2b22257211ba2db4a405fa1f`, wheel `a14d47ce7b4eda2a`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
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
| filter_project | comparable | 8.41 ms (8.10 ms to 9.16 ms) | 8.12 ms (7.69 ms to 9.08 ms) | 1.165 / 2.054 | 1.027 | 0.777 to 1.108 | 0.959 | 0.996 | 1.003 |
| window_lag | comparable | 67.16 ms (66.09 ms to 67.84 ms) | 67.26 ms (66.19 ms to 68.59 ms) | 1.133 / 1.246 | 1.000 | 0.993 to 1.012 | 1.003 | 1.003 | 0.992 |
| group_sum | comparable | 15.46 ms (14.84 ms to 18.39 ms) | 16.35 ms (14.85 ms to 18.17 ms) | 1.899 / 2.302 | 1.012 | 0.872 to 1.143 | 1.002 | 1.013 | 1.004 |
| sort_tail | comparable | 122.95 ms (119.90 ms to 128.16 ms) | 1.536 s (1.449 s to 1.632 s) | 2.457 / 1.166 | 12.363 | 11.933 to 12.920 | 7.005 | 12.365 | 2.300 |
| session_count | comparable | 7.34 ms (6.75 ms to 8.59 ms) | 7.10 ms (6.56 ms to 8.54 ms) | 1.259 / 1.747 | 1.000 | 0.866 to 1.082 | 0.988 | n/a | 0.997 |
| pattern_count | comparable | 6.83 ms (6.77 ms to 6.95 ms) | 7.22 ms (6.94 ms to 7.77 ms) | 1.022 / 1.240 | 1.014 | 0.989 to 1.123 | 1.071 | n/a | 0.999 |
| filter_project_10k | comparable | 1.82 ms (1.75 ms to 1.95 ms) | 1.79 ms (1.72 ms to 1.89 ms) | 1.090 / 0.438 | 0.992 | 0.937 to 1.010 | 0.996 | 0.978 | 1.002 |
| window_lag_10k | comparable | 2.29 ms (2.20 ms to 2.37 ms) | 2.34 ms (2.27 ms to 2.51 ms) | 0.848 / 1.106 | 1.007 | 0.953 to 1.148 | 0.992 | 0.993 | 1.001 |
| group_sum_10k | comparable | 2.84 ms (2.67 ms to 2.95 ms) | 3.14 ms (2.88 ms to 3.23 ms) | 0.693 / 1.147 | 1.114 | 0.970 to 1.171 | 1.239 | 1.114 | 1.003 |
| sort_tail_10k | comparable | 3.55 ms (3.45 ms to 3.70 ms) | 8.35 ms (8.04 ms to 8.67 ms) | 0.208 / 0.867 | 2.363 | 2.170 to 2.412 | 2.365 | 2.365 | 1.080 |
| session_count_10k | comparable | 0.74 ms (0.64 ms to 0.78 ms) | 0.67 ms (0.63 ms to 0.70 ms) | 0.639 / 0.656 | 0.966 | 0.826 to 1.049 | 0.985 | n/a | 1.001 |
| pattern_count_10k | comparable | 0.90 ms (0.87 ms to 1.01 ms) | 0.97 ms (0.91 ms to 1.03 ms) | 0.627 / 1.048 | 0.977 | 0.932 to 1.197 | 0.998 | n/a | 1.000 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| filter_project | comparable | 7.89 ms (7.70 ms to 8.27 ms) | 8.09 ms (7.43 ms to 8.73 ms) | 0.953 / 0.976 | 1.023 | 0.900 to 1.087 | 0.987 | 0.967 | 1.004 |
| window_lag | comparable | 68.20 ms (67.65 ms to 69.86 ms) | 67.21 ms (65.16 ms to 70.26 ms) | 1.087 / 1.378 | 0.974 | 0.956 to 1.039 | 0.991 | 0.965 | 1.008 |
| group_sum | comparable | 14.13 ms (13.33 ms to 14.54 ms) | 13.96 ms (13.37 ms to 14.51 ms) | 0.955 / 1.233 | 0.996 | 0.958 to 1.020 | 0.974 | 0.996 | 0.975 |
| sort_tail | comparable | 124.47 ms (116.65 ms to 131.31 ms) | 1.482 s (1.439 s to 1.596 s) | 1.199 / 1.771 | 12.247 | 11.984 to 14.050 | 6.527 | 12.248 | 2.078 |
| session_count | comparable | 6.41 ms (6.03 ms to 6.63 ms) | 6.07 ms (5.53 ms to 6.62 ms) | 1.625 / 1.805 | 0.945 | 0.875 to 1.085 | 1.022 | n/a | 1.003 |
| pattern_count | changed semantics | 6.75 ms (6.59 ms to 7.06 ms) | unverified | 1.521 / 1.095 | suppressed |  |  |  |  |
| filter_project_10k | comparable | 1.82 ms (1.69 ms to 1.87 ms) | 1.85 ms (1.75 ms to 1.95 ms) | 1.015 / 0.762 | 1.031 | 0.965 to 1.112 | 1.058 | 1.023 | 1.000 |
| window_lag_10k | comparable | 2.28 ms (2.23 ms to 2.44 ms) | 2.35 ms (2.29 ms to 2.47 ms) | 0.849 / 1.039 | 1.035 | 0.898 to 1.098 | 1.039 | 1.030 | 0.999 |
| group_sum_10k | comparable | 2.53 ms (2.46 ms to 2.56 ms) | 2.68 ms (2.53 ms to 2.80 ms) | 1.248 / 1.118 | 1.087 | 1.039 to 1.155 | 1.131 | 1.066 | 0.995 |
| sort_tail_10k | comparable | 3.67 ms (3.49 ms to 3.78 ms) | 8.84 ms (8.59 ms to 9.15 ms) | 1.214 / 0.456 | 2.396 | 2.293 to 2.617 | 2.116 | 2.399 | 1.102 |
| session_count_10k | comparable | 0.69 ms (0.63 ms to 0.73 ms) | 0.72 ms (0.65 ms to 0.79 ms) | 0.230 / 1.456 | 1.052 | 0.963 to 1.192 | 0.968 | n/a | 0.998 |
| pattern_count_10k | changed semantics | 0.99 ms (0.91 ms to 1.02 ms) | unverified | 3.311 / 1.986 | suppressed |  |  |  |  |

- `pattern_count`, `pattern_count_10k`: the base answers pattern-count-in-declared-order/1, the candidate pattern-count-in-read-order/1
- `pattern_count`, `pattern_count_10k`: candidate: pattern-count-in-read-order/1 defines no single answer
