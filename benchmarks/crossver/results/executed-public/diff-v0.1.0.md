# `main` against `v0.1.0`

- Base `main` (`commit:857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`): seqframe 0.3.0, commit `857a7f913a81c3e600a6f9d3e3bf9118bdf0f0b2`, wheel `35b5c04252e1376b`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
  - public v1 (`f63f1fab757a75c7`): 4 blocks of 5 trials after 2 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 8 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `v0.1.0` (`tag:v0.1.0`): ltseq 0.1.0, commit `7c268b64e9f0307d2b22257211ba2db4a405fa1f`, wheel `a14d47ce7b4eda2a`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `d6b71c9ae7a7d254`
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
| long_trips_small | comparable | 2.72 ms (2.63 ms to 2.84 ms) | 2.58 ms (2.44 ms to 2.74 ms) | 0.715 / 0.265 | 0.912 | 0.877 to 1.025 | 0.990 | 0.938 | 1.003 |
| zone_totals_small | comparable | 2.75 ms (2.62 ms to 2.93 ms) | 2.73 ms (2.58 ms to 2.94 ms) | 0.345 / 0.383 | 0.955 | 0.922 to 1.160 | 0.925 | 0.953 | 1.006 |
| zone_runs_small | comparable | 11.87 ms (11.58 ms to 12.31 ms) | 31.39 ms (31.08 ms to 32.14 ms) | 0.392 / 0.133 | 2.635 | 2.564 to 2.765 | 3.601 | n/a | 1.128 |
| long_trips_large | comparable | 15.60 ms (14.70 ms to 16.22 ms) | 14.90 ms (14.09 ms to 16.17 ms) | 0.242 / 0.603 | 0.977 | 0.881 to 1.088 | 0.978 | 0.963 | 1.003 |
| zone_totals_large | comparable | 13.68 ms (13.15 ms to 15.15 ms) | 14.44 ms (13.51 ms to 15.82 ms) | 0.535 / 0.094 | 1.014 | 0.934 to 1.102 | 1.010 | 1.017 | 1.005 |
| zone_runs_large | comparable | 260.83 ms (255.92 ms to 263.58 ms) | 783.78 ms (776.34 ms to 792.50 ms) | 0.049 / 0.064 | 3.013 | 2.950 to 3.060 | 4.707 | n/a | 3.872 |

## Defaults

Each build runs its own preferred adapter at its own default layout.

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| long_trips_small | comparable | 2.52 ms (2.32 ms to 2.68 ms) | 2.57 ms (2.39 ms to 2.63 ms) | 0.762 / 0.818 | 1.013 | 0.917 to 1.099 | 1.001 | 1.027 | 1.000 |
| zone_totals_small | comparable | 2.88 ms (2.74 ms to 2.99 ms) | 2.85 ms (2.72 ms to 3.04 ms) | 0.051 / 0.000 | 1.021 | 0.926 to 1.157 | 0.999 | 1.040 | 0.996 |
| zone_runs_small | comparable | 11.47 ms (11.00 ms to 11.97 ms) | 36.75 ms (36.25 ms to 37.07 ms) | 0.173 / 0.236 | 3.226 | 3.032 to 3.347 | 3.364 | n/a | 1.133 |
| long_trips_large | comparable | 11.88 ms (11.39 ms to 12.19 ms) | 11.25 ms (11.04 ms to 11.81 ms) | 0.021 / 0.559 | 0.954 | 0.940 to 0.970 | 0.984 | 0.980 | 1.011 |
| zone_totals_large | comparable | 11.44 ms (10.83 ms to 12.26 ms) | 11.21 ms (10.57 ms to 11.77 ms) | 0.490 / 0.294 | 0.961 | 0.914 to 1.036 | 0.973 | 0.960 | 1.011 |
| zone_runs_large | comparable | 269.19 ms (267.47 ms to 272.42 ms) | 760.49 ms (751.11 ms to 770.94 ms) | 0.093 / 0.060 | 2.804 | 2.770 to 2.902 | 4.816 | n/a | 4.068 |
