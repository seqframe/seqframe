# `main` against `main-again`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `6612ae6bcbc0c964`
  - foundation v1 (`bbfa140b2c327389`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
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
| filter_project | comparable | 8.41 ms (8.10 ms to 9.16 ms) | 8.38 ms (7.93 ms to 8.65 ms) | 1.165 / 1.015 | 1.009 | 0.814 to 1.049 | 0.986 | 0.986 | 1.005 |
| window_lag | comparable | 67.16 ms (66.09 ms to 67.84 ms) | 67.82 ms (67.00 ms to 69.37 ms) | 1.133 / 1.890 | 1.024 | 0.986 to 1.033 | 1.020 | 1.001 | 1.001 |
| group_sum | comparable | 15.46 ms (14.84 ms to 18.39 ms) | 15.14 ms (14.72 ms to 15.86 ms) | 1.899 / 1.260 | 0.909 | 0.825 to 1.017 | 0.957 | 0.910 | 1.011 |
| sort_tail | comparable | 122.95 ms (119.90 ms to 128.16 ms) | 124.27 ms (117.21 ms to 127.28 ms) | 2.457 / 3.669 | 1.004 | 0.983 to 1.030 | 0.995 | 1.004 | 0.896 |
| session_count | comparable | 7.34 ms (6.75 ms to 8.59 ms) | 6.74 ms (6.54 ms to 7.02 ms) | 1.259 / 1.228 | 0.928 | 0.720 to 0.989 | 0.863 | n/a | 0.993 |
| pattern_count | comparable | 6.83 ms (6.77 ms to 6.95 ms) | 6.78 ms (6.65 ms to 7.04 ms) | 1.022 / 0.820 | 0.979 | 0.867 to 1.044 | 1.001 | n/a | 1.002 |
| filter_project_10k | comparable | 1.82 ms (1.75 ms to 1.95 ms) | 1.84 ms (1.82 ms to 2.02 ms) | 1.090 / 1.524 | 1.034 | 0.994 to 1.082 | 1.031 | 1.043 | 0.998 |
| window_lag_10k | comparable | 2.29 ms (2.20 ms to 2.37 ms) | 2.32 ms (2.26 ms to 2.40 ms) | 0.848 / 1.308 | 1.011 | 0.979 to 1.045 | 1.001 | 1.023 | 1.002 |
| group_sum_10k | comparable | 2.84 ms (2.67 ms to 2.95 ms) | 3.10 ms (2.95 ms to 3.27 ms) | 0.693 / 1.446 | 1.088 | 1.010 to 1.205 | 1.189 | 1.084 | 1.007 |
| sort_tail_10k | comparable | 3.55 ms (3.45 ms to 3.70 ms) | 3.55 ms (3.19 ms to 3.74 ms) | 0.208 / 0.294 | 1.012 | 0.881 to 1.059 | 0.963 | 1.012 | 1.009 |
| session_count_10k | comparable | 0.74 ms (0.64 ms to 0.78 ms) | 0.71 ms (0.67 ms to 0.74 ms) | 0.639 / 1.031 | 1.012 | 0.958 to 1.057 | 1.019 | n/a | 1.001 |
| pattern_count_10k | comparable | 0.90 ms (0.87 ms to 1.01 ms) | 0.96 ms (0.92 ms to 1.06 ms) | 0.627 / 0.474 | 1.026 | 0.885 to 1.302 | 1.008 | n/a | 1.000 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| filter_project | comparable | 7.89 ms (7.70 ms to 8.27 ms) | 8.01 ms (7.72 ms to 8.28 ms) | 0.953 / 1.391 | 1.008 | 0.963 to 1.040 | 1.017 | 1.015 | 1.000 |
| window_lag | comparable | 68.20 ms (67.65 ms to 69.86 ms) | 69.87 ms (68.85 ms to 71.87 ms) | 1.087 / 1.952 | 1.019 | 1.004 to 1.049 | 1.019 | 1.127 | 1.006 |
| group_sum | comparable | 14.13 ms (13.33 ms to 14.54 ms) | 13.90 ms (13.51 ms to 14.67 ms) | 0.955 / 1.864 | 1.010 | 0.952 to 1.069 | 1.042 | 1.013 | 0.991 |
| sort_tail | comparable | 124.47 ms (116.65 ms to 131.31 ms) | 119.43 ms (116.67 ms to 122.77 ms) | 1.199 / 2.004 | 0.983 | 0.960 to 1.016 | 0.988 | 0.983 | 0.907 |
| session_count | comparable | 6.41 ms (6.03 ms to 6.63 ms) | 5.44 ms (5.27 ms to 6.10 ms) | 1.625 / 1.000 | 0.898 | 0.831 to 0.928 | 0.912 | n/a | 1.014 |
| pattern_count | comparable | 6.75 ms (6.59 ms to 7.06 ms) | 6.97 ms (6.80 ms to 7.21 ms) | 1.521 / 1.206 | 1.008 | 0.880 to 1.035 | 1.005 | n/a | 0.995 |
| filter_project_10k | comparable | 1.82 ms (1.69 ms to 1.87 ms) | 1.83 ms (1.78 ms to 1.85 ms) | 1.015 / 1.246 | 1.020 | 0.943 to 1.108 | 1.015 | 1.019 | 1.001 |
| window_lag_10k | comparable | 2.28 ms (2.23 ms to 2.44 ms) | 2.29 ms (2.24 ms to 2.35 ms) | 0.849 / 0.833 | 1.001 | 0.882 to 1.028 | 0.982 | 0.999 | 1.000 |
| group_sum_10k | comparable | 2.53 ms (2.46 ms to 2.56 ms) | 2.81 ms (2.73 ms to 2.91 ms) | 1.248 / 1.602 | 1.122 | 1.098 to 1.165 | 1.210 | 1.115 | 0.996 |
| sort_tail_10k | comparable | 3.67 ms (3.49 ms to 3.78 ms) | 3.68 ms (3.52 ms to 3.81 ms) | 1.214 / 0.546 | 1.013 | 0.914 to 1.064 | 1.035 | 1.013 | 1.000 |
| session_count_10k | comparable | 0.69 ms (0.63 ms to 0.73 ms) | 0.66 ms (0.61 ms to 0.70 ms) | 0.230 / 1.107 | 0.992 | 0.865 to 1.110 | 0.996 | n/a | 0.999 |
| pattern_count_10k | comparable | 0.99 ms (0.91 ms to 1.02 ms) | 0.98 ms (0.92 ms to 1.02 ms) | 3.311 / 3.173 | 1.009 | 0.896 to 1.025 | 0.981 | n/a | 1.000 |
