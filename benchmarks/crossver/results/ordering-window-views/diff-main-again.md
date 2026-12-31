# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `a4cff24b3bf022eb`
  - ordering v1 (`65fee4d3bcc9a157`): 6 blocks of 1 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `a4cff24b3bf022eb`
  - ordering v1 (`65fee4d3bcc9a157`): 6 blocks of 1 trials after 1 warm-ups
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
| trace_select_lag_parquet | comparable | 227.80 ms (225.20 ms to 229.33 ms) | 240.46 ms (228.92 ms to 247.81 ms) | 3.650 / 0.038 | 1.022 | 0.524 to 1.119 | 1.025 | 1.108 | 1.001 |
| trace_alias_lag_parquet | comparable | 227.83 ms (226.66 ms to 229.03 ms) | 226.68 ms (225.67 ms to 240.34 ms) | 0.179 / 3.275 | 0.992 | 0.973 to 1.996 | 0.990 | 0.963 | 1.002 |
| trace_resort_lag_parquet | comparable | 229.37 ms (224.65 ms to 229.66 ms) | 229.07 ms (226.34 ms to 242.06 ms) | 0.040 / 0.159 | 1.003 | 0.981 to 1.131 | 1.002 | 0.975 | 1.007 |
| trace_terminal_parquet | comparable | 121.30 ms (119.93 ms to 123.75 ms) | 119.73 ms (117.32 ms to 125.17 ms) | 6.116 / 0.262 | 0.990 | 0.732 to 1.073 | 0.999 | 1.109 | 1.001 |
| trace_select_lag_memory | comparable | 239.59 ms (237.46 ms to 241.23 ms) | 239.96 ms (238.41 ms to 246.51 ms) | 0.208 / 0.087 | 1.012 | 0.913 to 1.119 | 1.009 | 1.015 | 0.988 |
| trace_alias_lag_memory | comparable | 254.19 ms (241.90 ms to 269.05 ms) | 243.95 ms (242.62 ms to 244.46 ms) | 3.159 / 0.133 | 0.948 | 0.592 to 1.014 | 0.981 | 0.939 | 1.000 |
| trace_resort_lag_memory | comparable | 246.52 ms (242.47 ms to 259.12 ms) | 241.73 ms (239.21 ms to 244.44 ms) | 0.442 / 0.188 | 0.983 | 0.877 to 1.072 | 0.967 | 1.020 | 0.999 |
| trace_terminal_memory | comparable | 144.94 ms (144.67 ms to 145.02 ms) | 145.29 ms (143.27 ms to 146.56 ms) | 0.153 / 0.471 | 1.002 | 0.871 to 1.056 | 1.006 | 0.973 | 0.998 |
| trace_select_lag_stream | comparable | 129.75 ms (129.13 ms to 130.11 ms) | 126.58 ms (125.12 ms to 127.69 ms) | 0.783 / 0.105 | 0.968 | 0.782 to 1.036 | 0.968 | 0.998 | 1.003 |
| trace_alias_lag_stream | comparable | 127.02 ms (126.23 ms to 127.33 ms) | 126.17 ms (125.61 ms to 127.22 ms) | 0.151 / 3.798 | 1.004 | 0.987 to 1.691 | 1.004 | 0.982 | 1.001 |
| trace_resort_lag_stream | comparable | 126.65 ms (126.03 ms to 127.15 ms) | 127.75 ms (127.29 ms to 128.26 ms) | 0.355 / 0.088 | 1.005 | 0.959 to 1.256 | 1.005 | 1.033 | 1.003 |
| trace_terminal_stream | comparable | 1.61 ms (1.60 ms to 1.62 ms) | 1.58 ms (1.55 ms to 1.60 ms) | 0.684 / 0.370 | 0.973 | 0.927 to 1.011 | 0.973 | 1.000 | 1.000 |
