# `main` against `main-again`

- Base `main` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `e9d07215b10d06cb`
  - ordering v1 (`65fee4d3bcc9a157`): 4 blocks of 3 trials after 1 warm-ups
  - Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz, 4 usable CPUs, Debian GNU/Linux 13 (trixie)
- Candidate `main-again` (`commit:e9dec2352f6f22a981335aa6863a8d0e08847fb4`): seqframe 0.3.0, commit `e9dec2352f6f22a981335aa6863a8d0e08847fb4`, wheel `af4620e617fb76ff`, rustc 1.99.1 (58cf8f9c3 2026-10-13); run `e9d07215b10d06cb`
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
| trace_runs_parquet | comparable | 343.30 ms (336.08 ms to 353.69 ms) | 351.15 ms (336.99 ms to 369.55 ms) | 0.176 / 0.121 | 1.011 | 0.981 to 1.058 | 1.009 | n/a | 1.020 |
| trace_totals_parquet | comparable | 27.17 ms (26.67 ms to 27.85 ms) | 27.61 ms (26.89 ms to 27.86 ms) | 0.391 / 0.251 | 1.015 | 0.984 to 1.069 | 0.994 | 1.016 | 1.000 |
| trace_zone_size_parquet | comparable | 986.94 ms (974.81 ms to 1.004 s) | 1.003 s (992.30 ms to 1.019 s) | 0.095 / 0.129 | 1.015 | 0.988 to 1.019 | 1.010 | 1.007 | 0.932 |
| trace_runs_memory | comparable | 403.38 ms (399.80 ms to 411.95 ms) | 408.29 ms (403.27 ms to 422.31 ms) | 0.085 / 0.103 | 1.019 | 0.982 to 1.084 | 1.010 | n/a | 1.001 |
| trace_totals_memory | comparable | 7.13 ms (7.08 ms to 7.24 ms) | 7.14 ms (7.05 ms to 7.16 ms) | 1.062 / 0.286 | 0.998 | 0.990 to 1.008 | 0.995 | 0.999 | 1.000 |
| trace_zone_size_memory | comparable | 1.024 s (1.022 s to 1.038 s) | 1.032 s (1.026 s to 1.041 s) | 0.093 / 0.112 | 1.005 | 1.002 to 1.027 | 1.002 | 1.002 | 0.969 |
| trace_runs_stream | comparable | 198.78 ms (196.25 ms to 211.86 ms) | 217.83 ms (200.59 ms to 220.65 ms) | 0.085 / 0.092 | 1.009 | 0.986 to 1.113 | 1.007 | n/a | 1.000 |
| trace_totals_stream | comparable | 8.35 ms (8.28 ms to 8.48 ms) | 8.59 ms (8.26 ms to 8.98 ms) | 0.603 / 0.490 | 1.017 | 0.940 to 1.121 | 1.002 | 1.016 | 1.000 |
| trace_zone_size_stream | comparable | 979.41 ms (973.15 ms to 985.65 ms) | 963.83 ms (958.35 ms to 976.66 ms) | 0.133 / 0.133 | 0.988 | 0.977 to 0.993 | 0.988 | 0.988 | 1.034 |
