# `main` against `main-again`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
  - public v1 (`f63f1fab757a75c7`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
  - public v1 (`f63f1fab757a75c7`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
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
| long_trips_small | comparable | 2.72 ms (2.63 ms to 2.84 ms) | 2.70 ms (2.62 ms to 2.79 ms) | 0.715 / 0.889 | 1.002 | 0.943 to 1.028 | 1.010 | 0.990 | 1.000 |
| zone_totals_small | comparable | 2.75 ms (2.62 ms to 2.93 ms) | 2.84 ms (2.67 ms to 3.04 ms) | 0.345 / 0.518 | 1.006 | 0.907 to 1.066 | 1.019 | 1.010 | 1.001 |
| zone_runs_small | comparable | 11.87 ms (11.58 ms to 12.31 ms) | 12.00 ms (11.54 ms to 12.21 ms) | 0.392 / 0.135 | 1.010 | 0.961 to 1.049 | 1.015 | n/a | 0.989 |
| long_trips_large | comparable | 15.60 ms (14.70 ms to 16.22 ms) | 14.66 ms (13.97 ms to 15.34 ms) | 0.242 / 0.246 | 0.984 | 0.891 to 1.095 | 1.002 | 0.954 | 1.003 |
| zone_totals_large | comparable | 13.68 ms (13.15 ms to 15.15 ms) | 13.52 ms (12.92 ms to 14.40 ms) | 0.535 / 0.326 | 0.968 | 0.898 to 1.066 | 0.974 | 0.967 | 1.003 |
| zone_runs_large | comparable | 260.83 ms (255.92 ms to 263.58 ms) | 260.74 ms (259.30 ms to 264.07 ms) | 0.049 / 0.084 | 1.010 | 0.981 to 1.022 | 1.012 | n/a | 0.997 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| long_trips_small | comparable | 2.52 ms (2.32 ms to 2.68 ms) | 2.53 ms (2.40 ms to 2.69 ms) | 0.762 / 0.242 | 0.977 | 0.942 to 1.160 | 1.009 | 1.022 | 1.003 |
| zone_totals_small | comparable | 2.88 ms (2.74 ms to 2.99 ms) | 2.99 ms (2.82 ms to 3.16 ms) | 0.051 / 0.807 | 1.044 | 0.945 to 1.181 | 0.990 | 1.054 | 0.999 |
| zone_runs_small | comparable | 11.47 ms (11.00 ms to 11.97 ms) | 11.52 ms (11.28 ms to 11.97 ms) | 0.173 / 0.137 | 0.998 | 0.954 to 1.080 | 1.007 | n/a | 1.013 |
| long_trips_large | comparable | 11.88 ms (11.39 ms to 12.19 ms) | 12.25 ms (11.32 ms to 12.79 ms) | 0.021 / 0.306 | 1.004 | 0.957 to 1.085 | 1.011 | 1.079 | 0.996 |
| zone_totals_large | comparable | 11.44 ms (10.83 ms to 12.26 ms) | 11.34 ms (10.63 ms to 12.54 ms) | 0.490 / 0.144 | 0.976 | 0.924 to 1.150 | 1.000 | 0.978 | 1.004 |
| zone_runs_large | comparable | 269.19 ms (267.47 ms to 272.42 ms) | 269.04 ms (264.33 ms to 272.57 ms) | 0.093 / 0.079 | 0.999 | 0.990 to 1.020 | 0.997 | n/a | 1.001 |
