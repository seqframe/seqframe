# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `87b591b82112ef92`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `87b591b82112ef92`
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

- Base layout: target_partitions 1, batch_size 8192
- Candidate layout: target_partitions 1, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| trace_lag_parquet | comparable | 169.81 ms (167.67 ms to 171.67 ms) | 171.21 ms (167.42 ms to 175.99 ms) | 1.486 / 0.164 | 1.004 | 0.971 to 1.045 | 0.990 | 0.970 | 0.999 |
| trace_runs_parquet | comparable | 240.62 ms (238.51 ms to 246.16 ms) | 244.85 ms (239.99 ms to 247.98 ms) | 0.053 / 0.848 | 1.012 | 0.971 to 1.038 | 1.010 | n/a | 1.004 |
| trace_totals_parquet | comparable | 39.89 ms (39.49 ms to 40.02 ms) | 40.13 ms (39.11 ms to 40.34 ms) | 0.191 / 0.304 | 0.996 | 0.970 to 1.023 | 1.002 | 0.982 | 0.999 |
| trace_lag_memory | comparable | 134.03 ms (132.87 ms to 134.83 ms) | 135.17 ms (132.27 ms to 142.39 ms) | 0.056 / 0.068 | 1.012 | 0.977 to 1.186 | 1.009 | 1.015 | 1.000 |
| trace_runs_memory | comparable | 199.65 ms (194.80 ms to 203.16 ms) | 196.74 ms (195.32 ms to 201.40 ms) | 1.490 / 0.096 | 0.979 | 0.952 to 1.104 | 0.979 | n/a | 0.999 |
| trace_totals_memory | comparable | 23.08 ms (22.89 ms to 23.58 ms) | 23.14 ms (22.80 ms to 23.50 ms) | 0.137 / 0.356 | 1.004 | 0.979 to 1.018 | 1.004 | 0.986 | 1.000 |
| trace_lag_stream | comparable | 136.14 ms (133.40 ms to 142.21 ms) | 133.18 ms (132.09 ms to 133.75 ms) | 0.088 / 0.096 | 0.980 | 0.844 to 1.006 | 0.980 | 0.989 | 1.001 |
| trace_runs_stream | comparable | 195.99 ms (194.62 ms to 197.61 ms) | 199.74 ms (195.54 ms to 202.25 ms) | 0.151 / 1.095 | 1.018 | 0.998 to 1.056 | 1.018 | n/a | 1.000 |
| trace_totals_stream | comparable | 22.70 ms (22.54 ms to 23.01 ms) | 23.00 ms (22.83 ms to 23.23 ms) | 0.049 / 0.253 | 1.017 | 0.975 to 1.026 | 1.016 | 1.004 | 0.999 |
