# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `ca0b18a18e07fa44`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `ca0b18a18e07fa44`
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

- Base layout: target_partitions 4, batch_size 8192
- Candidate layout: target_partitions 4, batch_size 8192

| Workload | Status | Base wall | Candidate wall | Other CPU (base / candidate) | Wall ratio | Block range | CPU ratio | First output ratio | Peak RSS ratio |
|---|---|---|---|---|---|---|---|---|---|
| trace_lag_parquet | comparable | 239.39 ms (234.95 ms to 247.47 ms) | 252.33 ms (239.68 ms to 259.92 ms) | 0.918 / 0.086 | 1.047 | 1.009 to 1.076 | 1.043 | 0.989 | 1.009 |
| trace_filter_lag_parquet | comparable | 235.54 ms (226.52 ms to 244.63 ms) | 225.58 ms (221.18 ms to 237.35 ms) | 0.183 / 0.129 | 0.982 | 0.945 to 1.032 | 0.983 | 0.953 | 1.002 |
| trace_derive_lag_parquet | comparable | 256.17 ms (237.04 ms to 269.74 ms) | 241.09 ms (236.50 ms to 249.60 ms) | 0.957 / 0.653 | 0.987 | 0.876 to 1.000 | 0.984 | 0.974 | 1.018 |
| trace_lag_memory | comparable | 245.54 ms (243.19 ms to 250.51 ms) | 250.11 ms (246.14 ms to 255.08 ms) | 0.089 / 0.180 | 1.001 | 0.991 to 1.048 | 1.028 | 1.038 | 1.005 |
| trace_filter_lag_memory | comparable | 221.72 ms (203.35 ms to 225.30 ms) | 210.37 ms (201.01 ms to 215.99 ms) | 0.162 / 1.474 | 1.021 | 0.939 to 1.058 | 0.984 | 1.048 | 0.989 |
| trace_derive_lag_memory | comparable | 292.93 ms (271.58 ms to 299.37 ms) | 265.49 ms (253.44 ms to 292.05 ms) | 0.544 / 0.314 | 0.981 | 0.862 to 1.003 | 0.997 | 0.991 | 1.001 |
| trace_lag_stream | comparable | 130.18 ms (127.61 ms to 141.33 ms) | 130.90 ms (126.57 ms to 140.80 ms) | 1.811 / 0.076 | 0.990 | 0.805 to 1.251 | 0.990 | 0.936 | 1.006 |
| trace_filter_lag_stream | comparable | 176.78 ms (166.55 ms to 183.39 ms) | 171.38 ms (167.20 ms to 177.23 ms) | 0.082 / 0.121 | 1.006 | 0.845 to 1.023 | 1.014 | 1.035 | 1.009 |
| trace_derive_lag_stream | comparable | 222.50 ms (211.24 ms to 238.38 ms) | 232.13 ms (224.34 ms to 243.02 ms) | 0.105 / 0.711 | 1.063 | 0.870 to 1.174 | 1.061 | 1.056 | 0.998 |
