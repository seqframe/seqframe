# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `06935598008aa352`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `06935598008aa352`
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

- Base layout: target_partitions 8, batch_size 8192
- Candidate layout: target_partitions 8, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| trace_lag_parquet | comparable | 234.84 ms (233.85 ms to 238.75 ms) | 237.38 ms (233.68 ms to 238.84 ms) | 0.149 / 0.992 | 0.999 | 0.982 to 1.022 | 1.003 | 0.895 | 0.996 |
| trace_runs_parquet | comparable | 345.55 ms (341.74 ms to 350.70 ms) | 343.61 ms (339.07 ms to 348.99 ms) | 0.746 / 0.101 | 0.996 | 0.974 to 1.001 | 0.993 | n/a | 1.023 |
| trace_totals_parquet | comparable | 16.95 ms (16.51 ms to 17.36 ms) | 16.98 ms (16.49 ms to 17.25 ms) | 0.196 / 0.212 | 0.999 | 0.970 to 1.043 | 1.005 | 1.003 | 1.001 |
| trace_lag_memory | comparable | 258.63 ms (253.53 ms to 261.87 ms) | 260.41 ms (257.02 ms to 264.17 ms) | 0.862 / 0.154 | 1.011 | 0.982 to 1.018 | 0.996 | 1.036 | 1.001 |
| trace_runs_memory | comparable | 412.32 ms (405.27 ms to 423.93 ms) | 403.82 ms (402.23 ms to 422.26 ms) | 0.359 / 0.583 | 0.984 | 0.935 to 1.033 | 0.972 | n/a | 1.000 |
| trace_totals_memory | comparable | 7.54 ms (7.37 ms to 7.68 ms) | 7.47 ms (7.39 ms to 7.57 ms) | 0.444 / 0.257 | 0.995 | 0.973 to 1.006 | 0.997 | 0.995 | 1.000 |
| trace_lag_stream | comparable | 130.24 ms (127.45 ms to 137.41 ms) | 127.59 ms (124.42 ms to 133.58 ms) | 0.280 / 0.129 | 0.968 | 0.882 to 1.187 | 0.968 | 0.985 | 0.998 |
| trace_runs_stream | comparable | 197.03 ms (194.00 ms to 201.79 ms) | 200.22 ms (197.82 ms to 206.94 ms) | 0.120 / 0.062 | 1.022 | 0.989 to 1.104 | 1.022 | n/a | 0.989 |
| trace_totals_stream | comparable | 8.84 ms (8.61 ms to 9.07 ms) | 8.66 ms (8.54 ms to 8.87 ms) | 0.141 / 0.228 | 1.002 | 0.989 to 1.021 | 0.990 | 0.992 | 1.005 |
