# `main` against `branch`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
  - public v1 (`f63f1fab757a75c7`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `branch` (`commit:da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7`): seqframe 0.3.0, commit `da9813d4dce3e24d548b8bbaf50f9f1fcb1744e7`, wheel `4126787f93556aec`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
  - public v1 (`f63f1fab757a75c7`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: no
- Interleaved: yes
- Data `taxi-small-original`: file `9243c3ef7ae2e94e`, nyc_tlc_yellow_2023 v0.2.0, small/original; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`
- Data `taxi-small-ordered`: file `7f6999028124406f`, nyc_tlc_yellow_2023 v0.2.0, small/ordered; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`
- Data `taxi-large-original`: file `88d6d0d7a1491ac8`, nyc_tlc_yellow_2023 v0.2.0, large/original; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`
- Data `taxi-large-ordered`: file `3a6baba762a1d20e`, nyc_tlc_yellow_2023 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`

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
| long_trips_small | comparable | 2.72 ms (2.63 ms to 2.84 ms) | 2.75 ms (2.64 ms to 3.00 ms) | 0.715 / 0.137 | 0.989 | 0.937 to 1.059 | 0.998 | 0.977 | 0.998 |
| zone_totals_small | comparable | 2.75 ms (2.62 ms to 2.93 ms) | 2.80 ms (2.70 ms to 2.95 ms) | 0.345 / 0.192 | 1.015 | 0.924 to 1.172 | 1.037 | 1.004 | 1.004 |
| zone_runs_small | comparable | 11.87 ms (11.58 ms to 12.31 ms) | 11.71 ms (11.39 ms to 12.10 ms) | 0.392 / 0.047 | 0.995 | 0.940 to 1.025 | 0.970 | n/a | 0.990 |
| long_trips_large | comparable | 15.60 ms (14.70 ms to 16.22 ms) | 14.78 ms (14.36 ms to 15.09 ms) | 0.242 / 0.224 | 0.992 | 0.867 to 1.085 | 0.996 | 0.957 | 1.005 |
| zone_totals_large | comparable | 13.68 ms (13.15 ms to 15.15 ms) | 13.36 ms (12.95 ms to 14.54 ms) | 0.535 / 0.279 | 0.954 | 0.855 to 0.991 | 0.961 | 0.955 | 0.999 |
| zone_runs_large | comparable | 260.83 ms (255.92 ms to 263.58 ms) | 260.34 ms (256.50 ms to 266.54 ms) | 0.049 / 0.067 | 1.011 | 0.977 to 1.024 | 1.014 | n/a | 0.987 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| long_trips_small | comparable | 2.52 ms (2.32 ms to 2.68 ms) | 2.53 ms (2.50 ms to 2.73 ms) | 0.762 / 0.545 | 1.002 | 0.976 to 1.085 | 0.995 | 1.024 | 1.005 |
| zone_totals_small | comparable | 2.88 ms (2.74 ms to 2.99 ms) | 2.90 ms (2.70 ms to 3.09 ms) | 0.051 / 0.518 | 1.020 | 0.930 to 1.182 | 0.939 | 1.021 | 0.996 |
| zone_runs_small | comparable | 11.47 ms (11.00 ms to 11.97 ms) | 11.16 ms (10.83 ms to 11.41 ms) | 0.173 / 0.340 | 0.975 | 0.945 to 0.994 | 0.956 | n/a | 0.989 |
| long_trips_large | comparable | 11.88 ms (11.39 ms to 12.19 ms) | 11.89 ms (11.17 ms to 12.93 ms) | 0.021 / 0.089 | 1.026 | 0.915 to 1.075 | 1.007 | 1.009 | 0.996 |
| zone_totals_large | comparable | 11.44 ms (10.83 ms to 12.26 ms) | 11.43 ms (10.89 ms to 11.97 ms) | 0.490 / 0.272 | 1.006 | 0.945 to 1.054 | 1.007 | 1.005 | 1.003 |
| zone_runs_large | comparable | 269.19 ms (267.47 ms to 272.42 ms) | 272.76 ms (269.23 ms to 286.90 ms) | 0.093 / 0.095 | 1.011 | 0.989 to 1.084 | 1.011 | n/a | 1.001 |
