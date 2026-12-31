# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `09d06d627bd4a01d`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `09d06d627bd4a01d`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Same build: yes, so every ratio below is noise
- Interleaved: yes
- Data `taxi-2023-ordered`: file `3a6baba762a1d20e`, nyc_tlc_yellow_2023 v0.2.0, large/ordered; catalog commit `25fb468bf3ab`, manifest `6bf9ddecb8e78605`, which states the sources `32df6f67578fa86c`

Wall times show the median and 25th to 75th percentiles across trials.
Ratios are medians of within-block ratios of medians (candidate/base). The range covers wall ratios.
Other CPU shows the maximum cores used by other processes per side. Treat busy runs with caution.
Only validated answers to the same question get ratios. No threshold is applied.

## Equivalent contracts

Ratios require the same contract and pinned engine layout.

- Base layout: target_partitions 2, batch_size 8192
- Candidate layout: target_partitions 2, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| trace_lag_parquet | comparable | 219.49 ms (216.51 ms to 221.76 ms) | 215.07 ms (214.09 ms to 222.93 ms) | 1.129 / 0.127 | 0.990 | 0.968 to 1.093 | 0.990 | 0.990 | 0.993 |
| trace_runs_parquet | comparable | 327.39 ms (322.09 ms to 338.33 ms) | 336.92 ms (332.66 ms to 343.33 ms) | 0.125 / 0.708 | 1.015 | 0.991 to 1.052 | 1.016 | n/a | 0.987 |
| trace_totals_parquet | comparable | 36.97 ms (36.33 ms to 37.33 ms) | 36.62 ms (36.52 ms to 37.01 ms) | 0.165 / 0.194 | 0.990 | 0.980 to 1.018 | 0.998 | 0.990 | 0.988 |
| trace_lag_memory | comparable | 240.53 ms (231.03 ms to 249.23 ms) | 242.36 ms (237.90 ms to 250.09 ms) | 0.166 / 0.261 | 1.020 | 0.989 to 1.058 | 1.011 | 1.090 | 0.967 |
| trace_runs_memory | comparable | 405.18 ms (398.39 ms to 410.40 ms) | 401.42 ms (396.27 ms to 409.87 ms) | 0.628 / 0.662 | 0.991 | 0.963 to 1.014 | 0.993 | n/a | 1.054 |
| trace_totals_memory | comparable | 12.45 ms (12.30 ms to 12.85 ms) | 12.71 ms (12.54 ms to 13.10 ms) | 0.297 / 0.490 | 1.034 | 0.917 to 1.059 | 1.030 | 1.032 | 1.000 |
| trace_lag_stream | comparable | 125.53 ms (124.93 ms to 129.07 ms) | 125.24 ms (124.09 ms to 127.65 ms) | 0.110 / 0.063 | 1.000 | 0.920 to 1.061 | 1.000 | 0.980 | 1.000 |
| trace_runs_stream | comparable | 198.83 ms (196.79 ms to 205.22 ms) | 201.04 ms (200.35 ms to 222.30 ms) | 0.119 / 1.158 | 1.017 | 0.904 to 1.123 | 1.016 | n/a | 0.994 |
| trace_totals_stream | comparable | 14.01 ms (13.88 ms to 14.13 ms) | 14.14 ms (13.91 ms to 14.91 ms) | 0.540 / 0.111 | 0.999 | 0.959 to 1.089 | 1.004 | 1.002 | 1.001 |
